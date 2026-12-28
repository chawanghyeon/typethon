import ast
from collections.abc import Callable, Container, Iterable
from dataclasses import dataclass
from difflib import get_close_matches
from keyword import iskeyword

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import INNER_LINE, Applicability, Diagnostics, Fix, error_at, help_only, replaced
from typethon.diagnostics.private_names import private_name
from typethon.middle.natives import indented
from typethon.middle.near_names import OF_ITS_CLASS
from typethon.middle.typed_keys import (
    COPY,
    DEL,
    GET,
    GET_OR,
    ITEMS,
    KEYS,
    MAX_KEYS,
    ORDER,
    POP,
    POP_OR,
    PREFIX,
    PUT,
    SET,
    UPDATE,
    VALUES,
    TypedDecl,
    TypedKey,
    order_code,
)
from typethon.syntax.annotation_parts import generic_name, immutable, subscripts, takes_type_variables, union_parts
from typethon.syntax.astutil import placed, relocated, shared_at, tree_text
from typethon.syntax.declarations import classes_in
from typethon.syntax.expressions import is_constant, is_none, named, string_literal
from typethon.syntax.imports import drop_empty_imports
from typethon.syntax.made_names import parsed
from typethon.syntax.scopes import hide_locals
from typethon.syntax.statements import insert_at, insert_located, is_docstring
from typethon.syntax.walk import copied, walk

TYPING_NAMES = ("TypedDict", "NotRequired", "Required", "ReadOnly")
WRAPPERS = ("Required", "NotRequired", "ReadOnly")
SUPPORT = (
    ("dataclasses", "dataclass"),
    ("collections.abc", "Iterator"),
    ("typethon", "own"),
    ("typethon", "borrow"),
    ("typethon", "inout"),
    ("typing", "Self"),
)
Raw = tuple[str, ast.expr, bool, bool]
PLAIN_MEMBERS = {"str", "int", "float", "bool", "bytes", "None"}
METHOD_NAMES = {"keys": KEYS, "values": VALUES, "items": ITEMS, "copy": COPY, "update": UPDATE}
PICKED = {("get", False): GET, ("get", True): GET_OR, ("pop", False): POP, ("pop", True): POP_OR}
SHAPE = "a TypedDict body holds only keys like `name: str`"
AS_CLASS = "write `class Name(TypedDict):` with one `key: type` line for each key"
WITHOUT = "$ttd_without"
MUTABLE = "self: inout[Self]"


@dataclass
class Shape:
    decl: TypedDecl
    raw: list[Raw]


def take_imports(tree: ast.Module) -> None:
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "typing":
            node.names = [a for a in node.names if a.name not in TYPING_NAMES or a.asname is not None]
    drop_empty_imports(tree)


def is_typed(node: ast.ClassDef, known: Iterable[str]) -> bool:
    return any(named(b, ("TypedDict", *known)) for b in node.bases)


def holds_none(a: ast.expr) -> bool:
    parts = union_parts(a)
    if parts is not None:
        return any(map(holds_none, parts))
    name = generic_name(a)
    if name == "Optional":
        return True
    if name == "Union" and isinstance(a, ast.Subscript):
        return any(map(holds_none, subscripts(a)))
    return is_none(a)


def unwrapped(annotation: ast.expr, total: bool) -> tuple[ast.expr, bool, bool]:
    required, readonly, node = total, False, annotation
    while isinstance(node, ast.Subscript) and generic_name(node) in WRAPPERS:
        name = generic_name(node)
        required = name == "Required" or (required and name != "NotRequired")
        readonly = readonly or name == "ReadOnly"
        node = node.slice
    return node, required, readonly


def total_of(node: ast.ClassDef) -> bool:
    total = True
    for kw in node.keywords:
        if kw.arg != "total" or not isinstance(kw.value, ast.Constant) or not isinstance(kw.value.value, bool):
            raise error_at(kw, Code.INVALID_CLASS_DEFINITION, "a TypedDict takes only `total=True` or `total=False`")
        total = kw.value.value
    return total


def inherited(node: ast.ClassDef, shapes: dict[str, Shape]) -> list[Raw]:
    found: list[Raw] = []
    for base in node.bases:
        if named(base, ("TypedDict",)):
            continue
        if not isinstance(base, ast.Name) or base.id not in shapes:
            raise error_at(base, Code.INVALID_CLASS_DEFINITION, "a TypedDict inherits only from TypedDict classes")
        for entry in shapes[base.id].raw:
            if any(entry[0] == other[0] for other in found):
                raise error_at(base, Code.INVALID_CLASS_DEFINITION, f"the key `{entry[0]}` comes from two bases")
            found.append(entry)
    return found


def own_key(item: ast.stmt, total: bool, found: list[Raw]) -> Raw:
    if not (isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.value is None):
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, SHAPE, help_only("write each key as `name: type`"))
    name = item.target.id
    core, required, readonly = unwrapped(item.annotation, total)
    if name.startswith(PREFIX):
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, f"`{PREFIX}` starts the names of the methods of a key")
    if any(name == other[0] for other in found):
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, f"the key `{name}` is already a key of this TypedDict")
    if not required and holds_none(core):
        raise error_at(
            item.annotation,
            Code.INVALID_CLASS_DEFINITION,
            f"the key `{name}` may be missing and may hold None, which a missing key cannot tell from None",
            help_only("make the key required, or leave None out of its type"),
        )
    return name, core, required, readonly


def shape_of(node: ast.ClassDef, shapes: dict[str, Shape], unchanging: Container[str]) -> Shape:
    if node.decorator_list or takes_type_variables(node):
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, "a TypedDict takes no decorator and is not generic")
    total = total_of(node)
    raw = inherited(node, shapes)
    for item in node.body:
        if not (isinstance(item, ast.Pass) or is_docstring(item)):
            raw.append(own_key(item, total, raw))
    if not raw:
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, f"the TypedDict `{node.name}` has no key")
    if len(raw) > MAX_KEYS:
        message = f"a TypedDict has at most {MAX_KEYS} keys, and `{node.name}` has {len(raw)}"
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, message, help_only("group some keys in a nested TypedDict"))
    listed = enumerate(raw, 1)
    keys = tuple(TypedKey(name, i, req, ro, immutable(core, unchanging)) for i, (name, core, req, ro) in listed)
    return Shape(TypedDecl(node.name, keys), raw)


def functional_pairs(call: ast.Call) -> list[tuple[str, ast.expr]] | None:
    if len(call.args) == 2 and isinstance(call.args[1], ast.Dict):
        found = [
            (None if k is None else string_literal(k), v)
            for k, v in zip(call.args[1].keys, call.args[1].values, strict=True)
        ]
        return [(k, v) for k, v in found if k is not None] if all(k is not None for k, _ in found) else None
    if len(call.args) == 1:
        return [(kw.arg, kw.value) for kw in call.keywords if kw.arg is not None and kw.arg != "total"]
    return None


def unwritable_key(name: str, pairs: list[tuple[str, ast.expr]]) -> str | None:
    return next((k for k, _ in pairs if not k.isidentifier() or iskeyword(k) or private_name(k, name) != k), None)


def functional_fix(statement: ast.stmt, name: str, call: ast.Call) -> Fix:
    total = next((kw.value for kw in call.keywords if kw.arg == "total"), None)
    pairs = functional_pairs(call)
    partial = total is not None and is_constant(total, False)
    if not pairs or not (partial or total is None or is_constant(total, True)):
        return help_only(AS_CLASS)
    key = unwritable_key(name, pairs)
    if key is not None:
        return help_only(f"a class cannot name the key `{key}`: annotate the value as `Any`, or as a `dict`")
    flag = ", total=False" if partial else ""
    text = INNER_LINE.join([f"class {name}(TypedDict{flag}):", *(f"{k}: {tree_text(v)}" for k, v in pairs)])
    return Fix("write the TypedDict as a class", Applicability.UNSAFE, (replaced(statement, text),))


def assigned_to(tree: ast.Module, call: ast.Call) -> ast.stmt | None:
    return next((s for s in tree.body if isinstance(s, ast.Assign | ast.AnnAssign) and s.value is call), None)


def refuse_functional(tree: ast.Module, errors: Diagnostics) -> None:
    for node in [n for n in walk(tree) if isinstance(n, ast.Call) and named(n.func, ("TypedDict",))]:
        statement = assigned_to(tree, node)
        target = statement.targets[0] if isinstance(statement, ast.Assign) else getattr(statement, "target", None)
        fix = help_only(AS_CLASS)
        if statement is not None and isinstance(target, ast.Name):
            fix = functional_fix(statement, target.id, node)
        with errors.within():
            message = "a TypedDict is written as a class, so its keys are known where the class is read"
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, fix)


def nested_classes(tree: ast.Module, errors: Diagnostics) -> None:
    top = {id(n) for n in tree.body}
    for node in walk(tree):
        if isinstance(node, ast.ClassDef) and id(node) not in top and is_typed(node, ()):
            with errors.within():
                raise error_at(node, Code.INVALID_CLASS_DEFINITION, "a TypedDict is declared at the top of the module")


def method(head: str, body: list[str]) -> str:
    return "\n".join([f"def {head}:", *indented(body)])


def chain(decl: TypedDecl, body: Callable[[TypedKey], list[str]]) -> list[str]:
    lines: list[str] = []
    for i, key in enumerate(decl.keys):
        lines.append(f"{'if' if i == 0 else 'elif'} digit == {key.digit}:")
        lines += indented(body(key))
    return lines


def walked(decl: TypedDecl, body: Callable[[TypedKey], list[str]], holder: str = "self") -> list[str]:
    head = [f"code = {holder}.{ORDER}", "while code > 0:", "    digit = code % 16", "    code = code // 16"]
    return [*head, *indented(chain(decl, body))]


def when_present(key: TypedKey, line: str, holder: str = "self") -> list[str]:
    return [line] if key.required else [f"if {holder}.{key.name} is not None:", f"    {line}"]


def label(name: str) -> str:
    return repr(f"'{name}': ")


class Writer:
    def __init__(self, decl: TypedDecl, raw: list[Raw]) -> None:
        self.decl = decl
        self.cores = {name: core for name, core, _, _ in raw}
        self.types = {name: tree_text(core) for name, core in self.cores.items()}

    def optional(self, name: str) -> str:
        text = self.types[name]
        return text if holds_none(self.cores[name]) else f"{text} | None"

    def taken(self, key: TypedKey) -> str:
        text = self.types[key.name]
        return text if key.plain else f"own[{text}]"

    def uniform(self) -> str | None:
        found = [*dict.fromkeys(self.types.values())]
        if len(found) == 1 or not self.decl.plain:
            return found[0] if self.decl.plain else None
        members = [*dict.fromkeys(name for text in found for name in text.split(" | "))]
        return " | ".join(members) if PLAIN_MEMBERS.issuperset(members) else None

    def texts(self, displays: list[ast.Dict]) -> list[str]:
        setters = setters_of(self.decl, displays).items()
        found = [*self.shown(), *self.compared(), *self.picked(), *(self.setter(name, keys) for name, keys in setters)]
        for key in (k for k in self.decl.keys if not k.required):
            found += self.edited(key)
        if any(not k.required for k in self.decl.keys):
            found.append(self.without())
        if self.decl.plain:
            found += self.copied()
        return found

    def shown(self) -> list[str]:
        shown = walked(self.decl, lambda k: [f"parts.append({label(k.name)} + repr(self.{k.name}))"])
        text = [
            method("__repr__(self) -> str", ["parts: list[str] = []", *shown, 'return "{" + ", ".join(parts) + "}"'])
        ]
        counted = ["count = 0", f"code = self.{ORDER}", "while code > 0:", "    count += 1", "    code = code // 16"]
        text.append(method("__len__(self) -> int", [*counted, "return count"]))
        has = [
            f"if key == {k.name!r}:\n    return {'True' if k.required else f'self.{k.name} is not None'}"
            for k in self.decl.keys
        ]
        text.append(method("__contains__(self, key: str) -> bool", [*has, "return False"]))
        text.append(method("__iter__(self) -> Iterator[str]", [f"for name in self.{KEYS}():", "    yield name"]))
        return text

    def compared(self) -> list[str]:
        listed = walked(self.decl, lambda k: [f"yield {k.name!r}"])
        text = [method(f"{KEYS}(self) -> Iterator[str]", listed)]
        same = [f"if self.{k.name} != other.{k.name}:\n    return False" for k in self.decl.keys if k.required]
        for k in (k for k in self.decl.keys if not k.required):
            a, b = f"self.{k.name}", f"other.{k.name}"
            same.append(f"if ({a} is None) != ({b} is None):\n    return False")
            same.append(f"if {a} is not None and {b} is not None and {a} != {b}:\n    return False")
        text.append(method(f'__eq__(self, other: "{self.decl.name}") -> bool', [*same, "return True"]))
        return text

    def picked(self) -> list[str]:
        text: list[str] = []
        for k in self.decl.keys:
            text.append(method(f"{GET}{k.name}(self) -> borrow[{self.optional(k.name)}]", [f"return self.{k.name}"]))
            if k.plain:
                kind = self.types[k.name]
                other = f"self.{k.name}" if k.required else f"default if self.{k.name} is None else self.{k.name}"
                text.append(method(f"{GET_OR}{k.name}(self, default: {kind}) -> {kind}", [f"return {other}"]))
        return text

    def edited(self, k: TypedKey) -> list[str]:
        kind = self.types[k.name]
        grown = f"self.{ORDER} = self.{ORDER} + ({k.digit} << (4 * len(self)))"
        put = [f"if self.{k.name} is None:", f"    {grown}", f"self.{k.name} = value"]
        param = self.taken(k)
        text = [method(f"{PUT}{k.name}({MUTABLE}, value: {param}) -> None", put)]
        text.append(method(f"{DEL}{k.name}({MUTABLE}) -> None", self.dropped(k, [])))
        if k.plain:
            text.append(method(f"{POP}{k.name}({MUTABLE}) -> {kind}", self.dropped(k, ["return value"], True)))
            text.append(
                method(
                    f"{POP_OR}{k.name}({MUTABLE}, default: {kind}) -> {kind}",
                    self.dropped(k, ["return value"], True, True),
                )
            )
        return text

    def dropped(self, k: TypedKey, after: list[str], take: bool = False, fallback: bool = False) -> list[str]:
        name = f"self.{k.name}"
        missing = "return default" if fallback else f"raise KeyError({k.name!r})"
        taken = [f"value = {name}"] if take else []
        return [
            f"if {name} is None:",
            f"    {missing}",
            *taken,
            f"{name} = None",
            f"self.{ORDER} = self.{WITHOUT}({k.digit})",
            *after,
        ]

    def without(self) -> str:
        kept = ["kept = 0", "place = 0", f"code = self.{ORDER}", "while code > 0:", "    found = code % 16"]
        step = [
            "    code = code // 16",
            "    if found != digit:",
            "        kept = kept + (found << (4 * place))",
            "        place += 1",
        ]
        return method(f"{WITHOUT}(self, digit: int) -> int", [*kept, *step, "return kept"])

    def copied(self) -> list[str]:
        decl = self.decl
        fields = ", ".join(f"{k.name}=self.{k.name}" for k in decl.keys)
        text = [method(f'{COPY}(self) -> "{decl.name}"', [f"return {decl.name}({fields}, {ORDER}=self.{ORDER})"])]
        if not any(k.readonly for k in decl.keys):
            text.append(method(f'{UPDATE}({MUTABLE}, other: "{decl.name}") -> None', self.merged()))
        value = self.uniform()
        if value is None:
            return text
        values = walked(decl, lambda k: when_present(k, f"yield self.{k.name}"))
        items = walked(decl, lambda k: when_present(k, f"yield ({k.name!r}, self.{k.name})"))
        text.append(method(f"{VALUES}(self) -> Iterator[{value}]", values))
        text.append(method(f"{ITEMS}(self) -> Iterator[tuple[str, {value}]]", items))
        return text

    def setter(self, name: str, keys: list[TypedKey]) -> str:
        names = [k.name for k in keys]
        given = [n if names.count(n) == 1 and n != "self" else f"{n}_{i}" for i, n in enumerate(names)]
        params = [MUTABLE, *(f"{p}: {self.taken(k)}" for p, k in zip(given, keys, strict=True))]
        body = [
            f"self.{k.name} = {p}" if k.required else f"self.{PUT}{k.name}({p})"
            for p, k in zip(given, keys, strict=True)
        ]
        return method(f"{name}({', '.join(params)}) -> None", body or ["return"])

    def merged(self) -> list[str]:
        def stored(k: TypedKey) -> list[str]:
            line = f"self.{k.name} = other.{k.name}" if k.required else f"self.{PUT}{k.name}(other.{k.name})"
            return when_present(k, line, "other")

        if all(k.required for k in self.decl.keys):
            return [line for k in self.decl.keys for line in stored(k)]
        return walked(self.decl, stored, "other")


def methods_at(node: ast.ClassDef, texts: list[str]) -> list[ast.stmt]:
    methods = parsed("\n\n".join(texts)).body
    hide_locals(ast.Module(methods, []))
    return [relocated(n, node) for n in methods]


def lowered_class(node: ast.ClassDef, shape: Shape, displays: list[ast.Dict]) -> None:
    body: list[ast.stmt] = []
    for name, core, required, _ in shape.raw:
        annotation = copied(core)
        if not required:
            annotation = ast.BinOp(annotation, ast.BitOr(), ast.Constant(None))
        body.append(ast.AnnAssign(ast.Name(name, ast.Store()), annotation, None if required else ast.Constant(None), 1))
    body += parsed(f"{ORDER}: int").body
    node.body = [*(relocated(n, node) for n in body), *methods_at(node, Writer(shape.decl, shape.raw).texts(displays))]
    node.bases, node.keywords = [], []
    node.decorator_list = [relocated(ast.parse("dataclass(kw_only=True)", mode="eval").body, node)]


def add_support(tree: ast.Module, first: ast.stmt) -> None:
    imports: list[ast.stmt] = [ast.ImportFrom(module, [ast.alias(name)], 0) for module, name in SUPPORT]
    insert_located(tree, insert_at(tree), imports, first)


def order_made(tree: ast.Module, decls: dict[str, TypedDecl], errors: Diagnostics) -> None:
    for node in walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in decls:
            with errors.within():
                with_order(node, decls[node.func.id])


def setter_name(keys: list[TypedKey]) -> str:
    return SET + "_".join(str(key.digit) for key in keys)


def updating(tree: ast.Module) -> list[ast.Dict]:
    calls = [n for n in walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    return [c.args[0] for c in calls if vars(c.func)["attr"] == "update" and c.args and isinstance(c.args[0], ast.Dict)]


def setters_of(decl: TypedDecl, displays: list[ast.Dict]) -> dict[str, list[TypedKey]]:
    found = [[key_in(decl, k) for k in d.keys if k is not None] for d in displays]
    known = [[key for key in keys if key is not None] for keys in found if None not in keys]
    return {setter_name(keys): keys for keys in known}


def with_order(node: ast.Call, decl: TypedDecl) -> ast.Call:
    if node.args or any(kw.arg is None for kw in node.keywords):
        message = f"a TypedDict is made with keywords, as `{decl.name}(name=value)`"
        raise error_at(node, Code.INVALID_ARGUMENTS, message, help_only("name each key"))
    found: list[TypedKey] = []
    for kw in node.keywords:
        if kw.arg == ORDER:
            return node
        found.append(known_key(kw.arg or "", kw, decl))
    node.keywords.append(
        placed(ast.keyword(ORDER, placed(ast.Constant(order_code([k.digit for k in found])), node)), node)
    )
    return node


def key_in(decl: TypedDecl | None, written: ast.expr) -> TypedKey | None:
    text = string_literal(written)
    return None if decl is None or text is None else decl.get(text)


def known_key(text: str, at: ast.AST, decl: TypedDecl) -> TypedKey:
    key = decl.get(text)
    if key is not None:
        return key
    close = get_close_matches(text, [k.name for k in decl.keys], 1)
    fix = None
    if close and text.startswith("__") and close[0].endswith(text):
        fix = help_only(OF_ITS_CLASS.format(name=text))
    elif close and isinstance(at, ast.Constant):
        fix = Fix(f"use the key `{close[0]}`", Applicability.UNSAFE, (replaced(at, f'"{close[0]}"'),))
    hint = f" Did you mean `{close[0]}`?" if close else ""
    raise error_at(
        at,
        Code.INVALID_INDEX,
        f"`{decl.name}` has no key `{text}`.{hint}",
        fix or help_only(f"the keys are {decl.names()}"),
    )


def display_call(node: ast.Dict, decl: TypedDecl) -> ast.Call:
    pairs = [(string_literal(k) or "", k, v) for k, v in zip(node.keys, node.values, strict=True) if k is not None]
    keywords = [placed(ast.keyword(text, v), k) for text, k, v in pairs]
    call = placed(ast.Call(placed(ast.Name(decl.name, ast.Load()), node), [], keywords), node)
    return with_order(call, decl)


def lower_typed_dicts(tree: ast.Module, errors: Diagnostics, unchanging: Container[str]) -> dict[str, TypedDecl]:
    known = len(errors.found)
    take_imports(tree)
    refuse_functional(tree, errors)
    nested_classes(tree, errors)
    shapes: dict[str, Shape] = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and is_typed(node, shapes):
            with errors.within():
                shapes[node.name] = shape_of(node, shapes, unchanging)
    errors.settle_after(known, tree)
    classes = classes_in(tree.body, shapes)
    if not classes:
        return {}
    shapes = {node.name: shapes[node.name] for node in classes}
    displays = updating(tree)
    for node in classes:
        lowered_class(node, shapes[node.name], displays)
    add_support(tree, shared_at(classes[0]))
    decls = {name: shape.decl for name, shape in shapes.items()}
    order_made(tree, decls, errors)
    errors.settle_after(known, tree)
    return decls
