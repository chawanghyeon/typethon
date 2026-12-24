import ast
from collections.abc import Iterable
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.syntax.astutil import decorated_by, impure, is_docstring, loaded, named, placed, string_literal
from typethon.syntax.walk import Transformer, copied, walk
from typethon.validate.class_shape import initializer, type_annotations

TEXT = "args_text"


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


def text_of_arguments(args: list[ast.expr], at: ast.AST) -> ast.expr:
    if not args:
        return placed(ast.Constant(""), at)
    if len(args) == 1:
        single = args[0]
        if string_literal(single) is not None:
            return copied(single)
        return placed(ast.Call(text_name(at), [copied(single)], []), at)
    parts: list[ast.expr] = [placed(ast.Constant("("), at)]
    for i, arg in enumerate(args):
        parts += [placed(ast.Constant(", "), at)] if i else []
        parts.append(placed(ast.FormattedValue(copied(arg), ord("r"), None), at))
    return placed(ast.JoinedStr([*parts, placed(ast.Constant(")"), at)]), at)


def give_text(call: ast.Call, text: ast.expr) -> None:
    call.keywords.append(placed(ast.keyword(TEXT, text), call))


class Constructed(Transformer):
    def __init__(self, thrown: dict[str, str], texted: set[str], bare: set[str], reading: set[str]) -> None:
        self.thrown = thrown
        self.texted = texted
        self.bare = bare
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
        text = text_of_arguments([a.target if isinstance(a, ast.NamedExpr) else a for a in node.args], node)
        if name in self.bare:
            node.args = []
        give_text(node, text)

    def kept(self, arg: ast.expr) -> ast.expr:
        if not impure(arg) and not any(map(self.runs_code, walk(arg))):
            return arg
        self.count += 1
        target = placed(ast.Name(f"$x{self.count}", ast.Store()), arg)
        return placed(ast.NamedExpr(target, arg), arg)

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
        if isinstance(node, ast.ClassDef) and len(node.bases) == 1 and named(node.bases[0], (*known, *found)):
            found[node.name] = node
    return found


@dataclass
class Thrown:
    bases: dict[str, str] = field(default_factory=dict)
    texted: set[str] = field(default_factory=set)
    bare: set[str] = field(default_factory=set)
    methods: dict[str, set[str]] = field(default_factory=dict)
    overrides: dict[str, str] = field(default_factory=dict)

    def takes_text(self, init: ast.FunctionDef) -> None:
        init.args.args.append(placed(ast.arg(TEXT, text_name(init)), init))
        init.args.defaults.append(placed(ast.Constant(""), init))

    def initialize(self, node: ast.ClassDef, init: ast.FunctionDef, base: str) -> None:
        receiver = init.args.args[0].arg if init.args.args else "self"
        found = [s for s in init.body if isinstance(s, ast.Expr) and base_initializer(s.value)]
        call = found[0].value if found else None
        if base in self.bases:
            self.initialize_base(node, init, call, base)
        elif isinstance(call, ast.Call):
            if call.keywords:
                raise error_at(call, Code.INVALID_ARGUMENTS, "the `__init__` of a builtin exception takes no keywords")
            init.body[init.body.index(found[0])] = stored_text(receiver, text_of_arguments(call.args, call), call)
        else:
            self.takes_text(init)
            init.body.insert(0, stored_text(receiver, loaded(TEXT, init), init))
            self.texted.add(node.name)

    def initialize_base(self, node: ast.ClassDef, init: ast.FunctionDef, call: ast.expr | None, base: str) -> None:
        if not isinstance(call, ast.Call):
            raise error_at(
                init,
                Code.INVALID_CLASS_DEFINITION,
                f"`{node.name}.__init__` leaves the fields of `{base}` unset",
                help_only("call `super().__init__(...)` first"),
            )
        if base in self.bare:
            text = text_of_arguments(call.args, call)
            call.args = []
            give_text(call, text)
        elif base in self.texted:
            self.takes_text(init)
            give_text(call, loaded(TEXT, call))
            self.texted.add(node.name)

    def declare(self, node: ast.ClassDef, base: str) -> None:
        self.bases[node.name] = base
        own = {i.name for i in node.body if isinstance(i, ast.FunctionDef)} - {"__init__", "__str__", "__repr__"}
        inherited = self.methods.get(base, set())
        self.methods[node.name] = own | inherited
        self.overrides |= {node.name: min(own & inherited)} if own & inherited else {}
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


def stored_text(receiver: str, value: ast.expr, at: ast.AST) -> ast.stmt:
    target = placed(ast.Attribute(loaded(receiver, at), TEXT, ast.Store()), at)
    return placed(ast.AnnAssign(target, loaded("str", at), value, 0), at)


def bare_initializer(node: ast.ClassDef) -> ast.FunctionDef:
    [made] = ast.parse(f"def __init__(self, {TEXT}: str = '') -> None:\n    self.{TEXT}: str = {TEXT}").body
    assert isinstance(made, ast.FunctionDef)
    for part in walk(made):
        placed(part, node)
    return made


def lower_exception_classes(tree: ast.Module, known: Iterable[str]) -> Thrown:
    spelled, thrown = annotated_names(tree), Thrown()
    for name, node in exception_bases(tree, known).items():
        base = node.bases[0]
        assert isinstance(base, ast.Name)
        if base.id in thrown.bases or name in spelled or not all(map(is_plain, node.body)):
            thrown.declare(node, base.id)
    if thrown.bases:
        Constructed(thrown.bases, thrown.texted, thrown.bare, reading_methods(tree)).visit(tree)
    return thrown
