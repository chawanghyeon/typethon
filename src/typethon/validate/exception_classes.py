import ast
import builtins
from collections.abc import Callable, Container, Iterable, Mapping
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.middle.special import ANY_ARGUMENTS, ARGS_FORM, ARGS_HIDDEN, ARGS_TEXT, MADE_AGAIN
from typethon.syntax.astutil import placed
from typethon.syntax.declarations import decorated_by, functions_by_name
from typethon.syntax.expressions import impure, is_none, named, string_literal
from typethon.syntax.made_names import parsed
from typethon.syntax.names import own_stores
from typethon.syntax.new_nodes import loaded
from typethon.syntax.statements import is_docstring, replaced_in
from typethon.syntax.walk import Transformer, copied, own_nodes, walk
from typethon.validate.class_shape import class_bases, initializer, type_annotations
from typethon.validate.exception_bases import StandIns, check_exception_bases, check_shown_key
from typethon.validate.exception_dataclasses import write_exception_dataclasses
from typethon.validate.library_constants import literal

GIVEN = "$given"
EMPTY = {"list": "[]", "dict": "{}", "set": "set()"}


def is_plain(item: ast.stmt) -> bool:
    return isinstance(item, ast.Pass) or is_docstring(item)


def text_name(node: ast.AST) -> ast.Name:
    return loaded("str", node)


def base_initializer(e: ast.AST) -> bool:
    return (
        isinstance(e, ast.Call)
        and isinstance(e.func, ast.Attribute)
        and e.func.attr == "__init__"
        and isinstance(e.func.value, ast.Call)
        and named(e.func.value.func, ("super",))
    )


def literal_text(e: ast.expr) -> str | None:
    if is_none(e):
        return "None"
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and not e.args and not e.keywords:
        return EMPTY.get(e.func.id)
    ordered = isinstance(e, ast.List | ast.Dict | ast.Tuple) and not any(isinstance(n, ast.Set) for n in walk(e))
    value = literal(e) if ordered else None
    return None if value is None else repr(value)


def shown(arg: ast.expr, at: ast.AST) -> ast.expr:
    text = literal_text(arg)
    if text is not None:
        return placed(ast.Constant(text), at)
    return placed(ast.FormattedValue(copied(arg), ord("r"), None), at)


def text_of_arguments(args: list[ast.expr], at: ast.AST, keyed: bool) -> ast.expr:
    if not args:
        return placed(ast.Constant(""), at)
    if len(args) == 1 and keyed:
        return placed(ast.JoinedStr([shown(args[0], at)]), at)
    if len(args) == 1:
        single = args[0]
        if string_literal(single) is not None:
            return copied(single)
        if literal_text(single) is not None:
            return shown(single, at)
        return placed(ast.Call(text_name(at), [copied(single)], []), at)
    parts: list[ast.expr] = [placed(ast.Constant("("), at)]
    for i, arg in enumerate(args):
        parts += [placed(ast.Constant(", "), at)] if i else []
        parts.append(shown(arg, at))
    return placed(ast.JoinedStr([*parts, placed(ast.Constant(")"), at)]), at)


def form_of_arguments(args: list[ast.expr], at: ast.AST, keyed: bool, texts: Container[str]) -> ast.expr:
    if len(args) > 1:
        return placed(ast.Constant("*"), at)
    if not args:
        return placed(ast.Constant("()"), at)
    text = string_literal(args[0]) is not None or isinstance(args[0], ast.JoinedStr) or named(args[0], texts)
    if text and not keyed:
        return placed(ast.Constant(""), at)
    parts: list[ast.expr] = [placed(ast.Constant("("), at), shown(args[0], at), placed(ast.Constant(",)"), at)]
    return placed(ast.JoinedStr(parts), at)


def read_twice(arg: ast.expr, keyed: bool) -> bool:
    return literal_text(arg) is None and (keyed or not isinstance(arg, ast.JoinedStr))


def said(args: list[ast.expr], at: ast.AST, keyed: bool, texts: Container[str] = ()) -> dict[str, ast.expr]:
    form = form_of_arguments(list(map(read_again, args)), at, keyed, texts)
    return {ARGS_TEXT: text_of_arguments(args, at, keyed), ARGS_FORM: form}


def read_again(arg: ast.expr) -> ast.expr:
    return arg.target if isinstance(arg, ast.NamedExpr) else arg


def kept_as(name: str, arg: ast.expr) -> ast.expr:
    return placed(ast.NamedExpr(placed(ast.Name(name, ast.Store()), arg), arg), arg)


def give(call: ast.Call, texts: dict[str, ast.expr]) -> None:
    call.keywords += [placed(ast.keyword(name, text), call) for name, text in texts.items()]


class Constructed(Transformer):
    def __init__(self, thrown: "Thrown", reading: set[str]) -> None:
        self.thrown = thrown.bases
        self.texted = thrown.texted
        self.bare = thrown.bare
        self.keyed = thrown.keyed
        self.reading = reading
        self.count = 0

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id in self.texted:
            self.complete(node, node.func.id)
        return node

    def visit_Raise(self, node: ast.Raise) -> ast.Raise:
        if isinstance(node.exc, ast.Name) and node.exc.id in self.thrown:
            node.exc = placed(ast.Call(node.exc, [], []), node.exc)
        self.generic_visit(node)
        return node

    def complete(self, node: ast.Call, name: str) -> None:
        if name in self.bare and node.keywords:
            raise error_at(node, Code.INVALID_ARGUMENTS, f"`{name}` takes no keyword arguments")
        if name not in self.bare:
            node.args = [self.kept(arg) for arg in node.args]
            give(node, said(list(map(read_again, node.args)), node, name in self.keyed))
            return
        args, node.args = node.args, []
        twice = len(args) == 1 and read_twice(args[0], name in self.keyed)
        give(node, said([self.kept(arg) for arg in args] if twice else args, node, name in self.keyed))

    def kept(self, arg: ast.expr) -> ast.expr:
        if literal_text(arg) is not None or not (impure(arg) or any(map(self.runs_code, walk(arg)))):
            return arg
        self.count += 1
        return kept_as(f"$x{self.count}", arg)

    def runs_code(self, part: ast.AST) -> bool:
        if isinstance(part, ast.Subscript):
            return "__getitem__" in self.reading
        return isinstance(part, ast.JoinedStr) or (isinstance(part, ast.Attribute) and part.attr in self.reading)


def reading_methods(tree: ast.Module) -> set[str]:
    methods = [m for c in tree.body if isinstance(c, ast.ClassDef) for m in c.body if isinstance(m, ast.FunctionDef)]
    getters = {m.name for m in methods if decorated_by(m, "property")}
    return getters | ({"__getitem__"} & {m.name for m in methods})


def annotated_names(tree: ast.Module) -> set[str]:
    return {n.id for a in type_annotations(tree) for n in walk(a) if isinstance(n, ast.Name)}


def exception_bases(tree: ast.Module, known: Iterable[str]) -> dict[str, ast.ClassDef]:
    found: dict[str, ast.ClassDef] = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.bases and all(named(b, (*known, *found)) for b in node.bases):
            found[node.name] = node
    return found


def values_given(call: ast.Call, taken: list[str] | None) -> list[ast.expr | None]:
    named_values = {kw.arg: kw.value for kw in call.keywords}
    later = [] if taken is None else taken[len(call.args) :]
    return [*call.args, *(named_values.get(name) for name in later)]


def parameters(init: ast.FunctionDef) -> list[str]:
    return [a.arg for a in init.args.args[1:]]


def called_again(init: ast.FunctionDef, kept: tuple[str | None, ...]) -> bool:
    taken, optional = parameters(init), len(init.args.defaults)
    only_named = any(default is None for default in init.args.kw_defaults)
    return not only_named and len(taken) - optional <= len(kept) and [*kept] == taken[: len(kept)]


@dataclass
class Thrown:
    bases: dict[str, str] = field(default_factory=dict)
    beside: dict[str, tuple[str, ...]] = field(default_factory=dict)
    texted: set[str] = field(default_factory=set)
    bare: set[str] = field(default_factory=set)
    keyed: set[str] = field(default_factory=lambda: {"KeyError"})
    methods: dict[str, set[str]] = field(default_factory=dict)
    overrides: dict[str, str] = field(default_factory=dict)
    kept: int = 0
    carried: dict[str, tuple[list[str], tuple[str | None, ...]] | None] = field(default_factory=dict)
    remade: set[str] = field(default_factory=set)

    def carries(self, init: ast.FunctionDef, call: ast.Call, base: str) -> tuple[str | None, ...]:
        taken, above = self.carried.get(base) or (None, None)
        own = {*parameters(init)} - own_stores(init)
        given = [a.id if isinstance(a, ast.Name) and a.id in own else None for a in values_given(call, taken)]
        if taken is None or above is None:
            return tuple(given)
        held = dict(zip(taken, given, strict=False))
        return tuple(None if name is None else held.get(name) for name in above)

    def note_copies(self, node: ast.ClassDef, base: str) -> None:
        init = initializer(node)
        if node.lineno < 1:
            self.carried[node.name] = None
            return
        if init is None:
            self.carried |= {node.name: self.carried[base]} if base in self.carried else {}
            self.remade |= {node.name} if base in self.remade else set()
            return
        calls = [n for n in own_nodes(init) if isinstance(n, ast.Call) and base_initializer(n)]
        if not calls or init.args.vararg is not None or (base in self.carried and self.carried[base] is None):
            self.carried[node.name] = None
            return
        found = [self.carries(init, call, base) for call in calls]
        self.carried[node.name] = parameters(init), found[0]
        self.remade |= set() if all(called_again(init, kept) for kept in found) else {node.name}

    def takes_text(self, init: ast.FunctionDef) -> None:
        init.args.args += [placed(ast.arg(name, text_name(init)), init) for name in ARGS_HIDDEN]
        init.args.defaults += [placed(ast.Constant(""), init) for _ in ARGS_HIDDEN]

    def passed(self, init: ast.FunctionDef, call: ast.Call, keyed: bool) -> dict[str, ast.expr]:
        texts = {a.arg for a in init.args.args if a.annotation is not None and named(a.annotation, ("str",))}
        args = call.args
        if len(args) == 1 and impure(args[0]) and read_twice(args[0], keyed):
            self.kept += 1
            args = [kept_as(f"{GIVEN}{self.kept}", args[0])]
        return said(args, call, keyed, texts)

    def told(self, init: ast.FunctionDef, call: ast.Call, name: str) -> dict[str, ast.expr]:
        if call.keywords:
            raise error_at(call, Code.INVALID_ARGUMENTS, "the `__init__` of a builtin exception takes no keywords")
        return self.passed(init, call, name in self.keyed)

    def initialize(self, node: ast.ClassDef, init: ast.FunctionDef, base: str) -> None:
        receiver = init.args.args[0].arg if init.args.args else "self"
        found = [s for s in init.body if isinstance(s, ast.Expr) and base_initializer(s.value)]
        call = found[0].value if found else None
        branched = BranchedCalls(receiver, lambda call: self.told(init, call, node.name))
        if base in self.bases:
            self.initialize_base(node, init, base)
        elif isinstance(call, ast.Call):
            at = init.body.index(found[0])
            later = replaced_in(init.body[at + 1 :], branched)
            init.body[at:] = [*stored(receiver, self.told(init, call, node.name), call), *later]
        else:
            self.takes_text(init)
            init.body = replaced_in(init.body, branched)
            init.body[:0] = stored(receiver, {name: loaded(name, init) for name in ARGS_HIDDEN}, init)
            self.texted.add(node.name)

    def initialize_base(self, node: ast.ClassDef, init: ast.FunctionDef, base: str) -> None:
        calls = [n.value for n in own_nodes(init) if isinstance(n, ast.Expr) and base_initializer(n.value)]
        if not calls:
            raise error_at(
                init,
                Code.INVALID_CLASS_DEFINITION,
                f"`{node.name}.__init__` leaves the fields of `{base}` unset",
                help_only("call `super().__init__(...)` first"),
            )
        if base in self.texted and base not in self.bare:
            self.takes_text(init)
            self.texted.add(node.name)
        for call in calls:
            assert isinstance(call, ast.Call)
            if base in self.bare:
                texts = self.passed(init, call, node.name in self.keyed)
                call.args = []
                give(call, texts)
            elif base in self.texted:
                give(call, {name: loaded(name, call) for name in ARGS_HIDDEN})

    def declare(self, node: ast.ClassDef, bases: list[str]) -> None:
        base, *others = bases
        self.bases[node.name], self.beside[node.name] = base, tuple(others)
        own = {i.name for i in node.body if isinstance(i, ast.FunctionDef)} - {"__init__", "__str__", "__repr__"}
        inherited = self.methods.get(base, set())
        self.methods[node.name] = own | inherited
        self.overrides |= {node.name: min(own & inherited)} if own & inherited else {}
        self.note_copies(node, base)
        vars(node)[MADE_AGAIN] = node.name in self.remade
        init = initializer(node)
        if base not in self.bases:
            node.bases = []
        if init is not None:
            self.initialize(node, init, base)
            return
        if base not in self.bases:
            node.body = [*(i for i in node.body if not isinstance(i, ast.Pass)), bare_initializer(node)]
        if base not in self.bases or base in self.bare:
            self.bare.add(node.name)
        if base not in self.bases or base in self.texted:
            self.texted.add(node.name)


def stored(receiver: str, texts: dict[str, ast.expr], at: ast.AST) -> list[ast.stmt]:
    targets = {name: placed(ast.Attribute(loaded(receiver, at), name, ast.Store()), at) for name in texts}
    return [placed(ast.AnnAssign(targets[name], loaded("str", at), texts[name], 0), at) for name in texts]


class BranchedCalls(Transformer):
    def __init__(self, receiver: str, given: Callable[[ast.Call], dict[str, ast.expr]]) -> None:
        self.receiver = receiver
        self.given = given

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        return node

    def visit_Expr(self, node: ast.Expr) -> ast.stmt | list[ast.stmt]:
        call = node.value
        if not isinstance(call, ast.Call) or not base_initializer(call):
            return node
        fields = [(placed(ast.Attribute(loaded(self.receiver, call), n, ast.Store()), call), n) for n in ARGS_HIDDEN]
        texts = self.given(call)
        return [placed(ast.Assign([field], texts[name]), call) for field, name in fields]


def bare_initializer(node: ast.ClassDef) -> ast.FunctionDef:
    params = ", ".join(f"{name}: str = ''" for name in ARGS_HIDDEN)
    lines = [f"def __init__(self, {params}) -> None:", *(f"    self.{name}: str = {name}" for name in ARGS_HIDDEN)]
    [made] = parsed("\n".join(lines)).body
    assert isinstance(made, ast.FunctionDef)
    vars(made)[ANY_ARGUMENTS] = True
    for part in walk(made):
        placed(part, node)
    return made


class KeptText(Transformer):
    def __init__(self, receiver: str) -> None:
        self.receiver = receiver

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        method = node.func
        if not isinstance(method, ast.Attribute) or method.attr != "__str__" or node.args or node.keywords:
            return node
        above = method.value
        if not isinstance(above, ast.Call) or not named(above.func, ("super",)) or above.args:
            return node
        return placed(ast.Attribute(loaded(self.receiver, node), ARGS_TEXT, ast.Load()), node)


def shows_arguments(name: str, found: dict[str, ast.ClassDef]) -> bool:
    if name in found:
        own = "__str__" in functions_by_name(found[name].body)
        return not own and all(shows_arguments(base, found) for base in class_bases(found[name]))
    known = getattr(builtins, name, None)
    return isinstance(known, type) and known.__str__ in (BaseException.__str__, KeyError.__str__)


def write_kept_texts(found: dict[str, ast.ClassDef]) -> None:
    for node in found.values():
        kept = all(shows_arguments(base, found) for base in class_bases(node))
        for name, method in functions_by_name(node.body).items() if kept else ():
            if name != "__init__" and method.args.args and not decorated_by(method, "staticmethod"):
                KeptText(method.args.args[0].arg).visit(method)


def lower_exception_classes(tree: ast.Module, known: Mapping[str, tuple[str, ...]], errors: Diagnostics) -> Thrown:
    spelled, thrown = annotated_names(tree), Thrown()
    found = exception_bases(tree, known)
    write_kept_texts(found)
    write_exception_dataclasses(found, errors)
    stand_ins = StandIns({**known, **{name: tuple(class_bases(node)) for name, node in found.items()}})
    for name, node in found.items():
        bases, written = class_bases(node), node.bases
        thrown.keyed |= {name} if thrown.keyed.intersection(bases) else set()
        with errors.within():
            node.bases = written[:1]
            if bases[0] in thrown.bases or name in spelled or not all(map(is_plain, node.body)):
                thrown.declare(node, bases)
            else:
                node.bases = written
        with errors.within():
            holding = thrown.bases.keys() - {name}
            check_exception_bases(node, bases, stand_ins, holding)
            check_shown_key(node, bases, thrown.keyed, thrown.texted, holding)
    constructed = Constructed(thrown, reading_methods(tree))
    for stmt in tree.body if thrown.bases else []:
        with errors.within():
            constructed.visit(stmt)
    return thrown
