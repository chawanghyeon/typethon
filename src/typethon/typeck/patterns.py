import ast
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Edit, Fix, Span, error_at, help_only, inserted
from typethon.lowering.lower import Matched
from typethon.middle.program import Class, Enumeration
from typethon.middle.types import (
    BOOL,
    BUILTIN_CLASSES,
    FLOAT,
    INT,
    NONE,
    STR,
    ClassT,
    DynT,
    EnumT,
    LitT,
    Mode,
    NamedT,
    OptT,
    TupleT,
    Type,
    UnionT,
    present,
    runtime_class,
    runtime_lineage,
    show,
    union_member,
)
from typethon.syntax.astutil import source_text, tree_text
from typethon.typeck.context import CheckContext, Narrowed
from typethon.typeck.narrow import narrowed_to

Ctor = tuple[str, object]
ABSENT: Ctor = ("none", None)
PRESENT: Ctor = ("some", None)
TUPLE: Ctor = ("tuple", None)
LITERALS = (INT, STR, FLOAT)


@dataclass(frozen=True)
class Pat:
    ctor: Ctor | None = None
    args: tuple["Pat", ...] = ()
    alts: tuple["Pat", ...] = ()


WILD = Pat()
Row = list[Pat]


def single(t: Type) -> list[Ctor] | None:
    if isinstance(t, ClassT):
        return [("class", t.name)]
    if isinstance(t, UnionT):
        return [("variant", i) for i in range(len(t.members))]
    return [TUPLE] if isinstance(t, TupleT) else None


@dataclass(frozen=True)
class Space:
    enums: dict[str, Enumeration]
    classes: dict[str, Class]

    def lineage(self, name: str) -> list[str]:
        base = self.classes[name].base
        return [name, *([] if base is None else self.lineage(base))]

    def constructors(self, t: Type) -> list[Ctor] | None:
        if isinstance(t, OptT):
            return [ABSENT, PRESENT]
        if t == BOOL:
            return [("bool", True), ("bool", False)]
        if isinstance(t, LitT):
            return [("value", tree_text(ast.Constant(v))) for v in t.values]
        if isinstance(t, EnumT):
            return [("member", m) for m in self.enums[t.name].members]
        if isinstance(t, DynT):
            return [("class", k) for k in self.classes if t.name in self.lineage(k)]
        return single(t)

    def fields(self, t: Type, c: Ctor) -> list[Type]:
        if c == PRESENT and isinstance(t, OptT):
            return [t.inner]
        if c[0] == "class":
            return list(self.classes[str(c[1])].fields.values())
        if c[0] == "variant" and isinstance(t, UnionT):
            return [t.members[int(str(c[1]))]]
        return list(t.elems) if c == TUPLE and isinstance(t, TupleT) else []

    def shown(self, p: Pat, t: Type) -> str:
        if p.ctor is None:
            return "_"
        kind, value = p.ctor
        if isinstance(t, OptT | UnionT) and kind in ("some", "variant"):
            return self.shown_held(p, t)
        if kind == "member" and isinstance(t, EnumT):
            return f"{t.name}.{value}"
        if kind == "class":
            named = self.classes[str(value)].fields.items()
            given = [f"{n}={self.shown(a, ft)}" for (n, ft), a in zip(named, p.args, strict=True) if a != WILD]
            return f"{value}({', '.join(given)})"
        if kind == "tuple" and isinstance(t, TupleT):
            items = [self.shown(a, e) for a, e in zip(p.args, t.elems, strict=True)]
            return f"({', '.join(items)}{',' if len(items) == 1 else ''})"
        return "None" if kind == "none" else str(value)

    def shown_held(self, p: Pat, t: OptT | UnionT) -> str:
        if isinstance(t, OptT):
            return self.shown(p.args[0], t.inner)
        member = t.members[int(str(p.ctor[1] if p.ctor else 0))]
        return f"{runtime_class(member)}()" if p.args[0] == WILD else self.shown(p.args[0], member)


def expanded(rows: list[Row]) -> list[Row]:
    out: list[Row] = []
    for row in rows:
        out += expanded([[alt, *row[1:]] for alt in row[0].alts]) if row[0].alts else [row]
    return out


def specialized(rows: list[Row], c: Ctor, arity: int) -> list[Row]:
    return [
        [*(row[0].args if row[0].ctor == c else (WILD,) * arity), *row[1:]]
        for row in expanded(rows)
        if row[0].ctor in (c, None)
    ]


def defaulted(rows: list[Row]) -> list[Row]:
    return [row[1:] for row in expanded(rows) if row[0].ctor is None]


def heads(rows: list[Row]) -> set[Ctor]:
    return {row[0].ctor for row in expanded(rows) if row[0].ctor is not None}


def complete(rows: list[Row], t: Type, space: Space) -> list[Ctor] | None:
    every = space.constructors(t)
    return every if every is not None and set(every) <= heads(rows) else None


def useful(rows: list[Row], q: Row, types: list[Type], space: Space) -> bool:
    if not q:
        return not rows
    head, t = q[0], types[0]
    if head.alts:
        return any(useful(rows, [alt, *q[1:]], types, space) for alt in head.alts)
    if head.ctor is not None:
        inner = space.fields(t, head.ctor)
        return useful(specialized(rows, head.ctor, len(inner)), [*head.args, *q[1:]], [*inner, *types[1:]], space)
    every = complete(rows, t, space)
    if every is None:
        return useful(defaulted(rows), q[1:], types[1:], space)
    for c in every:
        inner = space.fields(t, c)
        if useful(specialized(rows, c, len(inner)), [*(WILD,) * len(inner), *q[1:]], [*inner, *types[1:]], space):
            return True
    return False


def missing(rows: list[Row], types: list[Type], space: Space) -> Row | None:
    if not types:
        return None if rows else []
    t = types[0]
    every = complete(rows, t, space)
    for c in every or []:
        inner = space.fields(t, c)
        found = missing(specialized(rows, c, len(inner)), [*inner, *types[1:]], space)
        if found is not None:
            return [Pat(c, tuple(found[: len(inner)])), *found[len(inner) :]]
    if every is not None:
        return None
    found = missing(defaulted(rows), types[1:], space)
    if found is None:
        return None
    seen = heads(rows)
    absent = [c for c in space.constructors(t) or [] if c not in seen]
    head = Pat(absent[0], (WILD,) * len(space.fields(t, absent[0]))) if seen and absent else WILD
    return [head, *found]


def reaching(rows: list[Row], t: Type, key: str, space: Space) -> Narrowed:
    union = present(t)
    if not isinstance(union, UnionT):
        return {}
    options = [(m, Pat(("variant", i), (WILD,))) for i, m in enumerate(union.members)]
    if isinstance(t, OptT):
        options = [(NONE, Pat(ABSENT)), *((m, Pat(PRESENT, (p,))) for m, p in options)]
    left = [m for m, p in options if useful(rows, [p], [t], space)]
    return narrowed_to(key, left) if left else {}


def case_lines(case: ast.match_case) -> Span:
    return Span(case.pattern.lineno, 0, (case.body[-1].end_lineno or case.pattern.lineno) + 1, 0)


def unreachable(case: ast.match_case) -> CompileError:
    fix = Fix("remove the case", Applicability.SAFE, (Edit(case_lines(case), ""),))
    return error_at(
        case.pattern, Code.UNREACHABLE_PATTERN, "this case can never run: the cases before it match all it matches", fix
    )


def not_covered(m: ast.Match, witness: str) -> CompileError:
    last = m.cases[-1]
    indent, body = " " * (last.pattern.col_offset - len("case ")), " " * last.body[0].col_offset
    text = f"{indent}case {witness}:\n{body}raise NotImplementedError\n"
    edit = inserted(case_lines(last).end_line, text)
    fix = Fix(f"add `case {witness}:` that raises", Applicability.UNSAFE, (edit,))
    return error_at(m.subject, Code.NON_EXHAUSTIVE_MATCH, f"the cases do not cover `{witness}`", fix)


def on_tuple_item(p: ast.pattern, test: str) -> CompileError:
    return error_at(
        p,
        Code.UNSUPPORTED_SYNTAX,
        f"{test}, which works on the subject or its fields, not yet on a tuple item",
        help_only("match the tuple item in a `match` of its own"),
    )


def mismatched(p: ast.pattern, what: str, t: Type) -> CompileError:
    return error_at(p, Code.INVALID_PATTERN, f"{what} can never match {show(t)}")


class Patterns(CheckContext):
    in_tuple: int

    def check_match(self, matched: Matched) -> None:
        m, space = matched.node, Space(self.enums, self.classes)
        t = NONE if matched.subject is None else self.expr(matched.subject, None, Mode.READ)
        rows: list[Row] = []
        self.in_tuple = 0
        key = None if matched.subject is None else self.path_key(matched.subject)
        for case in m.cases:
            if case is m.cases[-1] and matched.otherwise is not None and key is not None:
                self.otherwise[matched.otherwise] = reaching(rows, t, key, space)
            p = self.pattern(case.pattern, t)
            if not useful(rows, [p], [t], space):
                raise unreachable(case)
            if case.guard is None:
                rows.append([p])
        witness = missing(rows, [t], space)
        if witness is not None:
            raise not_covered(m, space.shown(witness[0], t))

    def pattern(self, p: ast.pattern, t: Type) -> Pat:
        return getattr(self, f"pattern_{type(p).__name__}")(p, t)

    def pattern_MatchAs(self, p: ast.MatchAs, t: Type) -> Pat:
        return WILD if p.pattern is None else self.pattern(p.pattern, t)

    def pattern_MatchOr(self, p: ast.MatchOr, t: Type) -> Pat:
        return Pat(alts=tuple(self.pattern(alt, t) for alt in p.patterns))

    def within(self, p: ast.pattern, t: Type, inner: Callable[[Type], Pat], cls: str, narrows: bool = False) -> Pat:
        if isinstance(t, OptT):
            return Pat(PRESENT, (self.within(p, t.inner, inner, cls, narrows),))
        i = union_member(t, cls) if isinstance(t, UnionT) else None
        if not isinstance(t, UnionT) or i is None:
            return inner(t)
        if narrows and self.in_tuple:
            raise on_tuple_item(p, f"this pattern tests which of {show(t)} the value holds")
        return Pat(("variant", i), (inner(t.members[i]),))

    def pattern_MatchSingleton(self, p: ast.MatchSingleton, t: Type) -> Pat:
        if p.value is None and isinstance(t, OptT):
            return Pat(ABSENT)
        return self.within(p, t, partial(self.singleton, p, t), "bool")

    def singleton(self, p: ast.MatchSingleton, t: Type, inner: Type) -> Pat:
        if p.value is None or inner != BOOL:
            raise mismatched(p, f"`{p.value}`", t)
        return Pat(("bool", p.value))

    def pattern_MatchValue(self, p: ast.MatchValue, t: Type) -> Pat:
        hint = present(t)
        found = self.expr(p.value, None if isinstance(hint, UnionT) else hint, Mode.READ)
        return self.within(p, t, partial(self.literal, p, t, found), runtime_class(found))

    def literal(self, p: ast.MatchValue, t: Type, found: Type, inner: Type) -> Pat:
        if found != inner or (inner not in LITERALS and not isinstance(inner, EnumT)):
            raise mismatched(p, f"a pattern of type {show(found)}", t)
        if isinstance(inner, EnumT) and isinstance(p.value, ast.Attribute):
            return Pat(("member", p.value.attr))
        return Pat(("value", source_text(p.value)))

    def pattern_MatchSequence(self, p: ast.MatchSequence, t: Type) -> Pat:
        return self.within(p, t, partial(self.sequence, p, t), "tuple", True)

    def sequence(self, p: ast.MatchSequence, t: Type, inner: Type) -> Pat:
        if not isinstance(inner, TupleT) or len(inner.elems) != len(p.patterns):
            raise mismatched(p, f"a sequence pattern of {len(p.patterns)} items", t)
        self.in_tuple += 1
        items = tuple(self.pattern(item, e) for item, e in zip(p.patterns, inner.elems, strict=True))
        self.in_tuple -= 1
        return Pat(TUPLE, items)

    def pattern_MatchClass(self, p: ast.MatchClass, t: Type) -> Pat:
        assert isinstance(p.cls, ast.Name)
        cls, union = self.instance_named(p.cls.id, t, p) or p.cls.id, present(t)
        lineage = Space(self.enums, self.classes).lineage(cls) if cls in self.classes else []
        for m in union.members if isinstance(union, UnionT) else []:
            if isinstance(m, ClassT | DynT) and m.name in lineage[1:]:
                raise error_at(
                    p,
                    Code.UNSUPPORTED_SYNTAX,
                    f"a `{cls}` pattern on {show(t)} tests the member and then its subclass, "
                    "which is not supported yet",
                    help_only(f"match `{m.name}()` here and its subclasses in a `match` of its own"),
                )
        return self.within(p, t, partial(self.class_pattern, p, cls, t), cls, True)

    def fields_given(self, p: ast.MatchClass, cls: str, declared: dict[str, Type]) -> dict[str, Pat]:
        given: dict[str, Pat] = {}
        for name, item in zip(p.kwd_attrs, p.kwd_patterns, strict=True):
            if name not in declared:
                raise error_at(p, Code.INVALID_PATTERN, f"`{cls}` has no field `{name}`")
            given[name] = self.pattern(item, declared[name])
        return given

    def class_pattern(self, p: ast.MatchClass, cls: str, t: Type, inner: Type) -> Pat:
        space = Space(self.enums, self.classes)
        if cls in BUILTIN_CLASSES:
            if cls not in runtime_lineage(inner):
                raise mismatched(p, f"`{cls}()`", t)
            return self.pattern(p.patterns[0], inner) if p.patterns else WILD
        if cls in self.record_nodes:
            if not (isinstance(inner, NamedT) and inner.name == cls):
                raise mismatched(p, f"a `{cls}` pattern", t)
            self.in_tuple += 1
            given = self.fields_given(p, cls, dict(zip(inner.names, inner.elems, strict=True)))
            self.in_tuple -= 1
            return Pat(TUPLE, tuple(given.get(n, WILD) for n in inner.names))
        every = space.constructors(inner) if isinstance(inner, ClassT | DynT) else None
        covered = [c for c in every or [] if cls in space.lineage(str(c[1]))]
        if not covered:
            raise mismatched(p, f"a `{cls}` pattern", t)
        if self.in_tuple and len(covered) < len(every or []):
            raise on_tuple_item(p, f"a `{cls}` pattern tests the object's class")
        given = self.fields_given(p, cls, self.classes[cls].fields)
        alts = tuple(Pat(c, tuple(given.get(n, WILD) for n in self.classes[str(c[1])].fields)) for c in covered)
        return alts[0] if len(alts) == 1 else Pat(alts=alts)
