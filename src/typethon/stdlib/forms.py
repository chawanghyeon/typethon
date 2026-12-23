import ast
import copy
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import repeat

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Edit, Fix, error_at, replaced, span_of
from typethon.middle.natives import built
from typethon.syntax.astutil import (
    N,
    NameMap,
    assigned_name,
    bool_literal,
    called_name,
    int_literal,
    is_literal,
    literal_type_name,
    loaded,
    named,
    only_positional,
    placed,
    string_literal,
    subscripts,
    tree_text,
    whole,
)

LOCATED = (ast.expr, ast.stmt, ast.arg, ast.keyword, ast.alias, ast.excepthandler, ast.pattern)
KEY_TYPES = ("int", "str", "bool")
VALUE_TYPES = ("int", "float", "str", "bool")
CLONE = "defaultdict_of_"
KEY_VAR = "K"
VALUE_VARS = ("V", "W", "X", "Y")
FREE_VARS = {name: f"${name}" for name in VALUE_VARS}
EXTRA_VARS = tuple(FREE_VARS.values())
CUSTOM = "custom_"
HEADS: dict[str, tuple[int, str, str]] = {
    "int": (0, "0", "int"),
    "float": (0, "0.0", "float"),
    "str": (0, '""', "str"),
    "bool": (0, "False", "bool"),
    "list": (1, "[]", "list"),
    "set": (1, "set()", "set"),
    "dict": (2, "{}", "dict"),
    "deque": (1, "deque()", "collections.deque"),
    "Counter": (1, "Counter()", "collections.Counter"),
    "OrderedDict": (2, "OrderedDict()", "collections.OrderedDict"),
}
LIBRARY_HEADS = ("deque", "Counter", "OrderedDict")
BUILTIN_HEADS = ("int", "float", "str", "bool", "list", "set", "dict")
DEFAULTDICT = ("collections", "defaultdict")
Key = tuple[str, str]


REPEATED = {2: "product_twice", 3: "product_thrice"}


def has_keyword(call: ast.Call, name: str) -> bool:
    return any(k.arg == name for k in call.keywords)


def repeated_product(node: ast.Call) -> str | None:
    count = int_literal(node.keywords[0].value)
    if len(node.keywords) != 1 or len(node.args) != 1 or count is None:
        return None
    return REPEATED.get(count)


def relocated(node: N, at: ast.AST) -> N:
    for part in ast.walk(node):
        if isinstance(part, LOCATED):
            placed(part, at)
    return node


def getter_part(arg: ast.expr, item: ast.Name, name: str) -> ast.expr | None:
    base = copy.deepcopy(item)
    if name == "itemgetter":
        return ast.Subscript(base, copy.deepcopy(arg), ast.Load()) if is_literal(arg) else None
    names = (string_literal(arg) or "").split(".")
    if not all(n.isidentifier() for n in names):
        return None
    out: ast.expr = base
    for attr in names:
        out = ast.Attribute(out, attr, ast.Load())
    return out


def lambda_of(node: ast.AST, params: list[str], body: ast.expr) -> ast.Lambda:
    arguments = ast.arguments([], [ast.arg(p) for p in params], None, [], [], None, [])
    return relocated(ast.Lambda(arguments, body), node)


def getter_lambda(node: ast.Call, name: str, param: str) -> ast.Lambda | None:
    item = ast.Name(param, ast.Load())
    parts = [getter_part(arg, item, name) for arg in node.args]
    if not parts or node.keywords or None in parts:
        return None
    found = [p for p in parts if p is not None]
    return lambda_of(node, [param], found[0] if len(found) == 1 else ast.Tuple(found, ast.Load()))


def partial_lambda(node: ast.Call, function: ast.expr, bound: list[ast.expr], params: list[str]) -> ast.Lambda:
    call = ast.Call(function, [*bound, *(ast.Name(p, ast.Load()) for p in params)], [])
    return lambda_of(node, params, call)


def counter_arguments(call: ast.Call) -> str | None:
    if len(call.args) + (1 if call.keywords else 0) > 1 or any(k.arg is None for k in call.keywords):
        return "`Counter` takes one iterable or mapping, or keywords, and not both"
    if call.keywords:
        given = ast.Dict([], [])
        for k in call.keywords:
            given.keys.append(placed(ast.Constant(k.arg), k))
            given.values.append(k.value)
        call.args = [placed(given, call)]
        call.keywords = []
    elif call.args and isinstance(call.args[0], ast.GeneratorExp):
        made = call.args[0]
        call.args = [placed(ast.ListComp(made.elt, made.generators), made)]
    return None


def chain_arguments(call: ast.Call) -> str | None:
    if call.keywords:
        return "`ChainMap` takes mappings, as `ChainMap(first, second)`; it has no keywords"
    if call.args:
        call.args = [placed(ast.List(call.args, ast.Load()), call)]
    return None


def plain_parameters(node: ast.FunctionDef) -> bool:
    a = node.args
    return not (a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs or a.defaults) and bool(a.args)


def returned_kind(value: ast.expr | None) -> str | None:
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id[:1].isupper():
        return value.func.id
    return literal_type_name(value)


def guessed_return(node: ast.FunctionDef) -> ast.expr | None:
    returns = [n for n in ast.walk(node) if isinstance(n, ast.Return)]
    kinds = {returned_kind(r.value) for r in returns}
    kind = kinds.pop() if len(kinds) == 1 else None
    if node.returns is not None or kind is None:
        return None
    return relocated(ast.Name(kind, ast.Load()), node)


def cache_problem(node: ast.FunctionDef, executable: bool) -> str | None:
    if not executable:
        return "keeps its results only in a program, as the values of an extension module are read-only"
    if node.args.args == [] and only_positional(node.args):
        return None if node.returns is not None else "needs its return type"
    if not plain_parameters(node):
        return "takes positional parameters without defaults"
    if not all(named(p.annotation, KEY_TYPES) for p in node.args.args):
        return "takes only `int`, `str` and `bool` parameters, which can be keys of its table"
    if not named(node.returns, VALUE_TYPES):
        return "of parameters returns an `int`, `float`, `str` or `bool`, which its table keeps by value"
    return None


def fresh(base: str, taken: set[str]) -> str:
    name = base
    while name in taken:
        name += "_"
    return name


def cached_function(node: ast.FunctionDef, memo: str, body: str, limit: int | None) -> list[ast.stmt]:
    assert node.returns is not None
    ret, params = tree_text(node.returns), [p.arg for p in node.args.args]
    if params:
        table, steps = keyed_steps(node, (memo, body, ret), limit)
    else:
        table = f"{memo}: list[{ret}] = []"
        steps = f"if len({memo}) == 0:\n    {memo}.append({body}())\nreturn {memo}[0]"
    wrapper = copy.deepcopy(node)
    wrapper.decorator_list = []
    wrapper.body = built(steps, node)
    node.name, node.decorator_list = body, []
    return [*built(table, node), relocated(wrapper, node), node]


def keyed_steps(node: ast.FunctionDef, names: tuple[str, str, str], limit: int | None) -> tuple[str, str]:
    memo, body, ret = names
    params = [p.arg for p in node.args.args]
    kinds = [p.annotation.id for p in node.args.args if isinstance(p.annotation, ast.Name)]
    key, result = fresh("key", set(params)), fresh("result", set(params))
    key_type = kinds[0] if len(kinds) == 1 else f"tuple[{', '.join(kinds)}]"
    key_value = params[0] if len(params) == 1 else f"({', '.join(params)})"
    renew = "" if limit is None else f"    {result} = {memo}.pop({key})\n    {memo}[{key}] = {result}\n"
    evict = "" if limit is None else f"if len({memo}) >= {limit}:\n    {memo}.pop(list({memo})[0])\n"
    steps = (
        f"{key} = {key_value}\nif {key} in {memo}:\n{renew}    return {memo}[{key}]\n"
        f"{result} = {body}({', '.join(params)})\n{evict}{memo}[{key}] = {result}\nreturn {result}"
    )
    return f"{memo}: dict[{key_type}, {ret}] = {{}}", steps


@dataclass(frozen=True)
class Factory:
    head: str
    view: ast.expr
    value: ast.expr
    free: tuple[str, ...]
    made: ast.expr
    shown: str | None
    builtin: bool
    index: int = 0

    @property
    def key(self) -> str:
        suffix = f"_{self.index}" if self.index else ""
        return self.head if self.builtin else f"{CUSTOM}{self.head}{suffix}"

    @property
    def sign(self) -> str:
        return ast.dump(self.view) + ast.dump(self.made)


def value_type(text: str) -> ast.expr:
    return NameMap(FREE_VARS).visit(ast.parse(text, mode="eval").body)


def builtin_factory(head: str) -> Factory:
    count = HEADS[head][0]
    view = value_type(head if count == 0 else f"{head}[{', '.join(VALUE_VARS[:count])}]")
    made = ast.parse(HEADS[head][1], mode="eval").body
    return Factory(head, view, copy.deepcopy(view), EXTRA_VARS[:count], made, f"<class '{HEADS[head][2]}'>", True)


SCALAR_NAMES = {bool: "bool", int: "int", float: "float", str: "str"}


def constant_type(e: ast.expr | None) -> str | None:
    if isinstance(e, ast.JoinedStr):
        return "str"
    return SCALAR_NAMES.get(type(e.value)) if isinstance(e, ast.Constant) else None


def uniform_type(items: Sequence[ast.expr | None]) -> str | None:
    kinds = {constant_type(item) for item in items}
    return kinds.pop() if len(kinds) == 1 and None not in kinds else None


def display_type(e: ast.expr) -> tuple[str, tuple[str, ...]] | None:
    if (scalar := constant_type(e)) is not None:
        return scalar, ()
    if isinstance(e, ast.List | ast.Set):
        head = "list" if isinstance(e, ast.List) else "set"
        item = uniform_type(e.elts)
        return (f"{head}[V]", EXTRA_VARS[:1]) if not e.elts else (f"{head}[{item}]", ()) if item else None
    if isinstance(e, ast.Dict) and not e.keys:
        return "dict[V, W]", EXTRA_VARS[:2]
    if isinstance(e, ast.Dict):
        key, value = uniform_type(e.keys), uniform_type(e.values)
        return (f"dict[{key}, {value}]", ()) if key and value else None
    if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Mult) and isinstance(e.left, ast.List):
        found = display_type(e.left)
        counted = isinstance(e.right, ast.Constant) and type(e.right.value) is int
        return found if found is not None and not found[1] and counted else None
    return None


def bind_pattern(pattern: ast.expr, given: ast.expr, free: Collection[str], found: dict[str, ast.expr]) -> bool:
    if named(pattern, free):
        known = found.setdefault(pattern.id, given)
        return ast.dump(known) == ast.dump(given)
    if type(pattern) is not type(given) or not isinstance(pattern, ast.Subscript):
        return ast.dump(pattern) == ast.dump(given)
    assert isinstance(given, ast.Subscript)
    parts, others = [pattern.value, *subscripts(pattern)], [given.value, *subscripts(given)]
    return len(parts) == len(others) and all(map(bind_pattern, parts, others, repeat(free), repeat(found)))


def shifted(view: ast.expr, free: tuple[str, ...]) -> tuple[ast.expr, tuple[str, ...]] | None:
    moved = {v: EXTRA_VARS[EXTRA_VARS.index(v) + 1] for v in free if v != EXTRA_VARS[-1]}
    if len(moved) != len(free):
        return None
    return NameMap(moved).visit(copy.deepcopy(view)), tuple(moved.values())


class Specialize(ast.NodeTransformer):
    def __init__(self, factory: Factory, name: str, renames: Mapping[str, str]) -> None:
        free = {hidden: renames.get(var, var) for var, hidden in FREE_VARS.items() if hidden in factory.free}
        named_in = NameMap({**renames, **free} if factory.builtin else free)
        self.value = named_in.visit(copy.deepcopy(factory.value))
        self.made = named_in.visit(copy.deepcopy(factory.made))
        self.shown = factory.shown
        self.params = [renames.get(KEY_VAR, KEY_VAR), *free.values()]
        self.name = name

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id == VALUE_VARS[0]:
            return relocated(copy.deepcopy(self.value), node)
        if node.id == "FACTORY":
            return relocated(ast.Constant(self.shown), node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == "made":
            return relocated(copy.deepcopy(self.made), node)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self.generic_visit(node)
        node.name = self.name
        names: list[ast.expr] = [loaded(name, node) for name in self.params]
        params = whole(names, node)
        node.bases = [placed(ast.Subscript(loaded("Generic", node), params, ast.Load()), node)]
        if self.shown is None:
            node.body = [m for m in node.body if not (isinstance(m, ast.FunctionDef) and m.name == "__repr__")]
        return node


def specialized(
    template: ast.ClassDef, factory: Factory, name: str, renames: Mapping[str, str] | None = None
) -> ast.ClassDef:
    node = Specialize(factory, name, renames or {}).visit(copy.deepcopy(template))
    return ast.fix_missing_locations(node)


def field_names(fields: ast.expr) -> list[str] | None:
    text = string_literal(fields)
    if text is not None:
        return text.replace(",", " ").split()
    if not isinstance(fields, ast.List | ast.Tuple):
        return None
    found = [string_literal(e) for e in fields.elts]
    return [f for f in found if f is not None] if None not in found else None


def namedtuple_class(node: ast.stmt) -> str | None:
    target, call = assigned_name(node), node.value if isinstance(node, ast.Assign) else None
    if target is None or not isinstance(call, ast.Call) or called_name(call) != "namedtuple":
        return None
    names = field_names(call.args[1]) if len(call.args) == 2 and not call.keywords else None
    if not names or string_literal(call.args[0]) != target:
        return None
    return "\n".join([f"class {target}(NamedTuple):", *(f"    {n}: int" for n in names)])


def imports_named_tuple(tree: ast.Module) -> bool:
    return any(
        isinstance(s, ast.ImportFrom) and s.module == "typing" and any(a.name == "NamedTuple" for a in s.names)
        for s in tree.body
    )


def namedtuple_fix(tree: ast.Module, stmt: ast.ImportFrom) -> Fix | None:
    classes = [
        (s, namedtuple_class(s)) for s in tree.body if "namedtuple" in ast.dump(s) and not isinstance(s, ast.ImportFrom)
    ]
    if not classes or any(text is None for _, text in classes):
        return None
    kept = [a.name for a in stmt.names if a.name != "namedtuple"]
    lines = [f"from {stmt.module} import {', '.join(kept)}"] if kept else []
    lines += [] if imports_named_tuple(tree) else ["from typing import NamedTuple"]
    edits = [replaced(stmt, "\n".join(lines))] if lines else [Edit(span_of(stmt), "")]
    edits += [replaced(s, text) for s, text in classes if text is not None]
    message = "write each as a `NamedTuple` class; its fields are `int` and need their real types"
    return Fix(message, Applicability.UNSAFE, tuple(edits))


def is_text_mode(call: ast.Call) -> bool:
    for kw in call.keywords:
        if kw.arg == "encoding" and (string_literal(kw.value) or "").lower() in ("utf-8", "utf8"):
            kw.arg, kw.value = "text", placed(ast.Constant(True), kw.value)
        if kw.arg in ("encoding", "errors"):
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, "typethon reads text as UTF-8; write `text=True`")
        if kw.arg in ("text", "universal_newlines"):
            given = bool_literal(kw.value)
            if given is not None:
                return given
            message = f"`{kw.arg}` is `True` or `False` written out, so the type of the output is known"
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, message)
    return False
