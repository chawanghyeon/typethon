import ast
import builtins
from collections.abc import Callable, Iterable
from contextlib import suppress
from dataclasses import dataclass

from typethon.libraries.python_packages.objects import NAME
from typethon.libraries.python_packages.stubs import Source, by_name, source_of
from typethon.middle.library import Known, Told
from typethon.middle.natives import PREFIX
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INT,
    NONE,
    STR,
    DictT,
    FrozenSetT,
    ListT,
    NamedT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    components,
    show,
)
from typethon.syntax.annotation_parts import last_name, subscripts, union_parts
from typethon.syntax.arguments import Bound, Parameters, bind, keyword_defaults, positional_defaults
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import is_none, string_literal
from typethon.syntax.imports import imported_by
from typethon.syntax.statements import assigned_value

DEEPEST = 16
SIMPLE = {"int": INT, "float": FLOAT, "str": STR, "bool": BOOL, "bytes": BYTES, "LiteralString": STR}
STANDS_FOR = {FLOAT: (FLOAT, INT, BOOL), INT: (INT, BOOL)}
HOLDERS = {
    name: name.lower() for held in ("List", "Set", "FrozenSet", "Dict", "Tuple") for name in (held, held.lower())
}
VARIED = "tuple of any length"
WRAPPERS = ("Annotated", "Final", "ClassVar", "Required", "NotRequired")
STRANGE = {"Protocol", "TypedDict", "NamedTuple", "Any", "type", "Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"}
PLAIN = {
    "overload",
    "staticmethod",
    "classmethod",
    "abstractmethod",
    "final",
    "deprecated",
    "override",
    "type_check_only",
}
PROPERTIES = {"property", "cached_property"}
KINDS: dict[type, str] = {ListT: "list", SetT: "set", FrozenSetT: "frozenset", DictT: "dict"}
CONVERTED: dict[Type, str] = {INT: "__int__", FLOAT: "__float__", BOOL: "__bool__"}


@dataclass(frozen=True)
class Module:
    name: str


@dataclass(frozen=True)
class Outside:
    name: str


@dataclass(frozen=True)
class Place:
    home: Source
    nodes: tuple[ast.stmt, ...]


@dataclass(frozen=True)
class Class:
    node: ast.ClassDef
    home: Source


@dataclass(frozen=True)
class Function:
    nodes: tuple[ast.FunctionDef, ...]
    home: Source
    owner: Class | None = None
    bound: bool = False


@dataclass(frozen=True)
class Instance:
    of: Class


@dataclass(frozen=True)
class Items:
    kind: str
    parts: tuple["Answer", ...]


Part = Module | Class | Function | Instance | Items | Type
Answer = tuple[Part, ...] | None
Reference = Module | Outside | Place | None


@dataclass(frozen=True)
class Scope:
    home: Source
    owner: Class | None = None
    deep: int = 0


def joined(answers: Iterable[Answer]) -> Answer:
    found: list[Part] = []
    for answer in answers:
        if answer is None:
            return None
        found += [part for part in answer if part not in found]
    return tuple(found) or None


def each(answer: Answer, f: Callable[[Part], Answer]) -> Answer:
    return None if answer is None else joined(map(f, answer))


def within(module: str, name: str, deep: int = 0) -> Reference:
    home = source_of(module)
    if home is None:
        return Outside(name)
    nodes = home.names.get(name)
    if nodes is not None:
        return followed(Place(home, tuple(nodes)), name, deep)
    if home.whole and source_of(f"{module}.{name}") is not None:
        return Module(f"{module}.{name}")
    whole = [home.module_of(i) for s in home.tree.body for i in imported_by(s) if i.name == "*"]
    found = [within(m, name, deep + 1) for m in whole if deep < DEEPEST]
    return next((r for r in found if isinstance(r, Module | Place)), None)


def followed(place: Place, name: str, deep: int) -> Reference:
    if len(place.nodes) != 1 or not isinstance(place.nodes[0], ast.Import | ast.ImportFrom):
        return place
    if deep > DEEPEST:
        return None
    i = next(i for i in imported_by(place.nodes[0]) if i.local == name)
    module = place.home.module_of(i)
    return Module(module if i.aliased else name) if i.whole else within(module, i.name, deep + 1)


def reference(home: Source, e: ast.expr, deep: int) -> Reference:
    if isinstance(e, ast.Name):
        return within(home.name, e.id, deep) or (Outside(e.id) if hasattr(builtins, e.id) else None)
    base = reference(home, e.value, deep) if isinstance(e, ast.Attribute) else None
    return within(base.name, e.attr, deep) if isinstance(e, ast.Attribute) and isinstance(base, Module) else None


def aliased(node: ast.stmt) -> ast.expr | None:
    if isinstance(node, ast.AnnAssign):
        return node.value if last_name(node.annotation) == "TypeAlias" else None
    return assigned_value(node)


def written(scope: Scope, ann: ast.expr) -> Answer:
    text = string_literal(ann)
    if text is not None:
        with suppress(SyntaxError):
            return written(scope, ast.parse(text, mode="eval").body)
        return None
    if is_none(ann):
        return (NONE,)
    parts = union_parts(ann)
    if parts is not None:
        return joined(written(scope, part) for part in parts)
    if isinstance(ann, ast.Subscript):
        return subscripted(scope, ann)
    return named(scope, reference(scope.home, ann, scope.deep))


def named(scope: Scope, found: Reference) -> Answer:
    if isinstance(found, Outside):
        if found.name == "Self" and scope.owner is not None:
            return instance(scope.owner)
        kind = HOLDERS.get(found.name)
        return (Items(kind, ()),) if kind else (SIMPLE[found.name],) if found.name in SIMPLE else None
    if not isinstance(found, Place) or len(found.nodes) != 1 or scope.deep > DEEPEST:
        return None
    node = found.nodes[0]
    if isinstance(node, ast.ClassDef):
        return instance(Class(node, found.home))
    value = aliased(node)
    return None if value is None else written(Scope(found.home, None, scope.deep + 1), value)


def subscripted(scope: Scope, ann: ast.Subscript) -> Answer:
    base, given = reference(scope.home, ann.value, scope.deep), subscripts(ann)
    if not isinstance(base, Outside):
        return named(scope, base)
    if base.name in ("Optional", "Union"):
        return joined([*(written(scope, a) for a in given), *([(NONE,)] if base.name == "Optional" else [])])
    if base.name in WRAPPERS:
        return written(scope, given[0])
    if base.name == "Literal":
        return joined(literal(a) for a in given)
    kind = HOLDERS.get(base.name)
    if kind is None:
        return None
    varied = kind == "tuple" and isinstance(given[-1], ast.Constant) and given[-1].value is ...
    return (Items(VARIED if varied else kind, tuple(written(scope, a) for a in (given[:1] if varied else given))),)


def literal(e: ast.expr) -> Answer:
    found = SIMPLE.get(type(e.value).__name__) if isinstance(e, ast.Constant) else None
    return (found,) if found is not None else (NONE,) if is_none(e) else None


def bases(cls: Class, deep: int = 0) -> list[Class | Outside] | None:
    found: list[Class | Outside] = [cls]
    for base in cls.node.bases:
        held = reference(cls.home, base.value if isinstance(base, ast.Subscript) else base, deep)
        node = held.nodes[0] if isinstance(held, Place) and len(held.nodes) == 1 else None
        above: list[Class | Outside] | None = [held] if isinstance(held, Outside) else None
        if isinstance(held, Place) and isinstance(node, ast.ClassDef) and deep < DEEPEST:
            above = bases(Class(node, held.home), deep + 1)
        if above is None:
            return None
        found += above
    return found


def instance(cls: Class) -> Answer:
    above = bases(cls)
    return (
        None if above is None or any(isinstance(b, Outside) and b.name in STRANGE for b in above) else (Instance(cls),)
    )


def attribute(part: Part, name: str) -> Answer:
    if isinstance(part, Module):
        return valued(within(part.name, name), 0)
    cls = part.of if isinstance(part, Instance) else part
    if not isinstance(cls, Class) or instance(cls) is None:
        return None
    for owner in bases(cls) or []:
        nodes = by_name(owner.node.body).get(name) if isinstance(owner, Class) else None
        if nodes is not None and isinstance(owner, Class):
            return member(owner, cls, nodes, isinstance(part, Instance))
    return None


def decorators(node: ast.AST) -> set[str]:
    marked = isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    return {last_name(d.func if isinstance(d, ast.Call) else d) or "" for d in node.decorator_list} if marked else set()


def functions(nodes: Iterable[ast.stmt]) -> tuple[ast.FunctionDef, ...]:
    found = tuple(n for n in nodes if isinstance(n, ast.FunctionDef) and decorators(n) <= PLAIN)
    return found if len(found) == len(list(nodes)) else ()


def member(owner: Class, cls: Class, nodes: list[ast.stmt], held: bool) -> Answer:
    first, scope = nodes[0], Scope(owner.home, cls)
    if isinstance(first, ast.AnnAssign):
        return written(scope, first.annotation)
    if isinstance(first, ast.FunctionDef) and decorators(first) & PROPERTIES:
        return written(scope, first.returns) if held and first.returns is not None else None
    found, marks = functions(nodes), decorators(first)
    given = held or "classmethod" in marks or any(f.name == "__new__" for f in found)
    bound = given and "staticmethod" not in marks
    return (Function(found, owner.home, cls, bound),) if found else None


def valued(found: Reference, deep: int) -> Answer:
    if isinstance(found, Module):
        return (found,)
    if not isinstance(found, Place) or deep > DEEPEST:
        return None
    defined = functions(found.nodes)
    if defined:
        return (Function(defined, found.home),)
    return assigned(found.home, found.nodes[0], deep) if len(found.nodes) == 1 else None


def assigned(home: Source, node: ast.stmt, deep: int) -> Answer:
    if isinstance(node, ast.ClassDef):
        return (Class(node, home),)
    value = aliased(node)
    if isinstance(node, ast.AnnAssign) and value is None:
        return written(Scope(home), node.annotation)
    return None if value is None else evaluated(home, value, deep + 1)


def evaluated(home: Source, e: ast.expr, deep: int) -> Answer:
    if isinstance(e, ast.Constant):
        return literal(e) if e.value is not None else None
    if isinstance(e, ast.Name):
        return valued(reference(home, e, 0), deep)
    if isinstance(e, ast.Attribute) and deep <= DEEPEST:
        return each(evaluated(home, e.value, deep + 1), lambda part: attribute(part, e.attr))
    return None


def parameters(a: ast.arguments, bound: bool) -> tuple[Parameters, dict[str, ast.expr | None]]:
    placed = positional_defaults(a)[int(bound) :]
    every = [*placed, *keyword_defaults(a)]
    only = {p.arg for p in a.posonlyargs} | {p.arg for p, _ in placed if p.arg.startswith("__")}
    params = Parameters(
        [p.arg for p, _ in every],
        len(placed),
        [p.arg for p, default in every if default is None],
        sorted(only),
        a.vararg is not None,
        a.kwarg is not None,
    )
    return params, {p.arg: p.annotation for p, _ in every}


@dataclass(frozen=True)
class Reader:
    known: Known

    def value(self, e: ast.expr) -> Answer:
        if isinstance(e, ast.Name):
            return self.loaded(self.known.held(e.id))
        if isinstance(e, ast.Attribute):
            return each(self.value(e.value), lambda part: attribute(part, e.attr))
        if isinstance(e, ast.Call):
            return each(self.value(e.func), lambda part: self.called(part, e))
        if isinstance(e, ast.Subscript):
            return each(self.value(e.value), lambda part: self.item(part, e))
        return None

    def loaded(self, e: ast.expr | None) -> Answer:
        if not isinstance(e, ast.Call):
            return None
        words = [a.value for a in e.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
        kind = (called_name(e) or "").removeprefix(f"{PREFIX}{NAME}_")
        if kind == "member":
            return valued(within(words[0], words[1]), 0)
        if kind == "held":
            return self.value(e.args[0])
        return (Module(words[0].partition(".")[0] if kind == "root" else words[0]),)

    def called(self, part: Part, call: ast.Call) -> Answer:
        if isinstance(part, Function):
            return self.returned(part, call)
        if isinstance(part, Instance):
            return each(attribute(part, "__call__"), lambda found: self.called(found, call))
        if not isinstance(part, Class) or part.node.keywords:
            return None
        made = attribute(part, "__new__")
        return instance(part) if made is None else each(made, lambda found: self.called(found, call))

    def item(self, part: Part, e: ast.Subscript) -> Answer:
        if isinstance(part, Instance):
            call = ast.Call(e.value, [e.slice], [])
            return each(attribute(part, "__getitem__"), lambda found: self.called(found, call))
        if not isinstance(part, Items) or part.kind not in ("list", "dict", VARIED) or not part.parts:
            return None
        return (part,) if isinstance(e.slice, ast.Slice) else part.parts[-1]

    def returned(self, f: Function, call: ast.Call) -> Answer:
        marked = [n for n in f.nodes if "overload" in decorators(n)]
        fitting = [n for n in marked or f.nodes if self.fits(f, n, call)]
        scope = Scope(f.home, f.owner)
        return joined(None if n.returns is None else written(scope, n.returns) for n in fitting)

    def fits(self, f: Function, node: ast.FunctionDef, call: ast.Call) -> bool:
        params, annotations = parameters(node.args, f.bound)
        bound, scope = bind(call, params), Scope(f.home, f.owner)
        if not isinstance(bound, Bound):
            return False
        pairs = [(annotations[name], value) for name, value in bound.given.items()]
        return all(ann is None or self.takes(written(scope, ann), value) for ann, value in pairs)

    def takes(self, answer: Answer, value: ast.expr) -> bool:
        given = NONE if is_none(value) else self.known.types.get(value)
        return given is None or allows(answer, given)


def allows(answer: Answer, t: Type) -> bool:
    if answer is None:
        return True
    held = [*choices(t.inner), NONE] if isinstance(t, OptT) else choices(t)
    return any(possible(part, m) for part in answer for m in held)


def choices(t: Type) -> list[Type]:
    return list(t.members) if isinstance(t, UnionT) else [t]


def possible(part: Part, t: Type) -> bool:
    simple = t in (*SIMPLE.values(), NONE)
    if not simple and (isinstance(t, NamedT) or not isinstance(t, ListT | SetT | DictT | TupleT)):
        return True
    if isinstance(part, Items):
        return not simple and holds(part, t)
    if isinstance(part, Module | Class | Function | Instance):
        return False
    return simple and t in STANDS_FOR.get(part, (part,))


def holds(part: Items, t: Type) -> bool:
    inner = components(t)
    if isinstance(t, TupleT | VarTupleT):
        varied = part.kind == VARIED or isinstance(t, VarTupleT)
        same = part.kind in ("tuple", VARIED) and (varied or not part.parts or len(part.parts) == len(inner))
        return same and (varied or all(map(allows, part.parts, inner)))
    return KINDS.get(type(t)) == part.kind and all(map(allows, part.parts, inner))


def typed(answer: Answer) -> Type | None:
    if answer is None:
        return None
    present = [part for part in answer if part != NONE]
    if len(present) != 1 or isinstance(present[0], Module | Class | Function | Instance):
        return None
    found = holder(present[0]) if isinstance(present[0], Items) else present[0]
    return OptT(found) if found is not None and len(present) < len(answer) else found


def holder(part: Items) -> Type | None:
    inner = [t for answer in part.parts if (t := typed(answer)) is not None]
    if not inner or len(inner) < len(part.parts):
        return None
    if part.kind == "tuple":
        return TupleT(tuple(inner))
    if part.kind == "dict":
        return DictT(inner[0], inner[1]) if len(inner) == 2 else None
    return {"list": ListT, "set": SetT, "frozenset": FrozenSetT, VARIED: VarTupleT}[part.kind](inner[0])


def shown(answer: Answer) -> str:
    return " | ".join(map(shown_part, answer or ()))


def shown_part(part: Part) -> str:
    if isinstance(part, Module):
        return "a module"
    if isinstance(part, Class):
        return f"the class `{part.node.name}`"
    if isinstance(part, Function):
        return "a function"
    if isinstance(part, Instance):
        return part.of.node.name
    if not isinstance(part, Items):
        return show(part)
    inner = ", ".join("Any" if held is None else shown(held) for held in part.parts)
    kind, more = ("tuple", ", ...") if part.kind == VARIED else (part.kind, "")
    return f"{kind}[{inner}{more}]" if inner else kind


def converts(answer: Answer, t: Type) -> bool:
    for part in answer or ():
        if part in (INT, BOOL) and t in (INT, FLOAT):
            continue
        above = (bases(part.of) or []) if isinstance(part, Instance) else []
        derived = any(isinstance(b, Outside) and SIMPLE.get(b.name) == t for b in above)
        if not derived and (t not in CONVERTED or attribute(part, CONVERTED[t]) is None):
            return False
    return True


def told(e: ast.expr, known: Known) -> Told | None:
    answer = Reader(known).value(e)
    if answer is None:
        return None
    return Told(shown(answer), typed(answer), lambda t: allows(answer, t), lambda t: converts(answer, t))
