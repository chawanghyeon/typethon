import ast
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    INNER_LINE,
    Applicability,
    CompileError,
    Edit,
    Fit,
    Fix,
    Span,
    error_at,
    help_only,
    source_lines,
)
from typethon.expand.unreached import never_given, raised_in_place
from typethon.lowering.patterns import Matched
from typethon.middle.program import Class, Enumeration
from typethon.middle.special import ancestry
from typethon.middle.types import (
    BOOL,
    BUILTIN_CLASSES,
    EXCEPTION,
    FLOAT,
    INT,
    JSONV,
    NONE,
    STR,
    ClassT,
    DynT,
    EnumT,
    ListT,
    LitT,
    Mode,
    NamedT,
    OptT,
    Type,
    UnionT,
    VarTupleT,
    number_pairs,
    parts_of,
    present,
    runtime_class,
    runtime_lineage,
    sequenced,
    show,
    union_member,
)
from typethon.syntax.astutil import source_text, tree_text
from typethon.syntax.branches import goes_on_after
from typethon.syntax.rebinding import end, start
from typethon.syntax.walk import walk
from typethon.typeck.conditions import narrowed_to
from typethon.typeck.expressions import expr
from typethon.typeck.instances import instance_named
from typethon.typeck.lineage import class_type
from typethon.typeck.narrowing import EXCLUDED, HELD, KIND_TYPES, TABLES, path_key
from typethon.typeck.state import FnCtxt, Narrowed

Ctor = tuple[str, object]
ABSENT: Ctor = ("none", None)
PRESENT: Ctor = ("some", None)
TUPLE: Ctor = ("tuple", None)
LITERALS = (INT, STR, FLOAT)
NULL: Ctor = ("kind", "None")
KINDS: list[Ctor] = [NULL, *(("kind", name) for name in KIND_TYPES if name != "tuple")]


@dataclass(frozen=True)
class Pat:
    ctor: Ctor | None = None
    args: tuple["Pat", ...] = ()
    alts: tuple["Pat", ...] = ()


WILD = Pat()
CASE = re.compile(r"\s*case\b")


Row = list[Pat]


def single(t: Type) -> list[Ctor] | None:
    if t == JSONV:
        return KINDS
    if isinstance(t, ClassT):
        return [("class", t.name)]
    if isinstance(t, UnionT):
        return [("variant", i) for i in range(len(t.members))]
    return [TUPLE] if sequenced(t) else None


@dataclass(frozen=True)
class Space:
    enums: dict[str, Enumeration]
    classes: dict[str, Class]

    def lineage(self, name: str) -> list[str]:
        return ancestry(self.classes, name)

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
            held = [k for k, c in self.classes.items() if not c.protocol]
            return [("class", k) for k in held if t.name in self.lineage(k)]
        return single(t)

    def fields(self, t: Type, c: Ctor) -> list[Type]:
        if c == PRESENT and isinstance(t, OptT):
            return [t.inner]
        if c[0] == "kind":
            return [KIND_TYPES[str(c[1])]] if c != NULL and c[1] not in TABLES else []
        if c[0] == "class":
            return list(self.classes[str(c[1])].fields.values())
        if c[0] == "items" and isinstance(t, ListT | VarTupleT):
            return [t.elem] * int(str(c[1]))
        if c[0] == "variant" and isinstance(t, UnionT):
            return [t.members[int(str(c[1]))]]
        return list(parts_of(t)) if c == TUPLE else []

    def shown(self, p: Pat, t: Type) -> str:
        if p.ctor is None:
            return "_"
        kind, value = p.ctor
        if isinstance(t, OptT | UnionT | ClassT) and kind in ("some", "variant", "kind"):
            return self.shown_held(p, t)
        if kind == "member" and isinstance(t, EnumT):
            return f"{t.name}.{value}"
        if kind == "class":
            named = self.classes[str(value)].fields.items()
            given = [f"{n}={self.shown(a, ft)}" for (n, ft), a in zip(named, p.args, strict=True) if a != WILD]
            return f"{value}({', '.join(given)})"
        if kind == "tuple" and sequenced(t):
            items = [self.shown(a, e) for a, e in zip(p.args, parts_of(t), strict=True)]
            return f"({', '.join(items)}{',' if len(items) == 1 else ''})"
        return "None" if kind == "none" else str(value)

    def shown_kind(self, p: Pat, name: str) -> str:
        value = "" if p.args in ((), (WILD,)) else self.shown(p.args[0], KIND_TYPES[name])
        return name if name == "None" else f"{name}({value})"

    def shown_held(self, p: Pat, t: OptT | UnionT | ClassT) -> str:
        if isinstance(t, ClassT):
            return self.shown_kind(p, str(p.ctor[1] if p.ctor else "None"))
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


def kinds_left(rows: list[Row], key: str, space: Space) -> Narrowed:
    found = [(c, Pat(c, (WILD,) * len(space.fields(JSONV, c)))) for c in KINDS]
    left = [str(c[1]) for c, p in found if useful(rows, [p], [JSONV], space)]
    gone: Narrowed = {f"{key}{EXCLUDED}{name}": NONE for name in TABLES if name not in left}
    if left == ["int", "bool"]:
        left = ["int"]
    known = len(left) == 1 and left != ["None"]
    return {**gone, f"{key}{HELD}": KIND_TYPES[left[0]]} if known else gone


def class_left(cx: FnCtxt, rows: list[Row], t: Type, subject: ast.expr, space: Space) -> Type | None:
    base = present(t)
    if not isinstance(base, DynT):
        return None
    options = [(c, Pat(c, (WILD,) * len(space.fields(base, c)))) for c in space.constructors(base) or []]
    held = [(c, Pat(PRESENT, (p,)) if isinstance(t, OptT) else p) for c, p in options]
    left = [str(c[1]) for c, p in held if useful(rows, [p], [t], space)]
    shared = [name for name in space.lineage(left[0]) if all(name in space.lineage(c) for c in left)] if left else []
    if not shared or shared[0] == base.name or (isinstance(t, OptT) and useful(rows, [Pat(ABSENT)], [t], space)):
        return None
    if class_type(cx, shared[0]) == DynT(shared[0]):
        cx.downcasts.setdefault((base.name, shared[0]), subject)
    return class_type(cx, shared[0])


def reaching(rows: list[Row], t: Type, key: str, space: Space) -> Narrowed:
    if t == JSONV:
        return kinds_left(rows, key, space)
    union = present(t)
    if not isinstance(union, UnionT):
        return {}
    options = [(m, Pat(("variant", i), (WILD,))) for i, m in enumerate(union.members)]
    if isinstance(t, OptT):
        options = [(NONE, Pat(ABSENT)), *((m, Pat(PRESENT, (p,))) for m, p in options)]
    left = [m for m, p in options if useful(rows, [p], [t], space)]
    return narrowed_to(key, left) if left else {}


def written_case(source: str, case: ast.match_case) -> ast.match_case:
    cases = [n for n in walk(ast.parse(source)) if isinstance(n, ast.match_case)]
    return next((n for n in cases if start(n.pattern) == start(case.pattern)), case)


def case_span(source: str, case: ast.match_case) -> Span:
    line, col = start(case.pattern)
    above = source_lines(source)[:line]
    above[-1:] = [text.encode()[:col].decode() for text in above[-1:]]
    first = next((i for i in range(len(above), 0, -1) if CASE.match(above[i - 1])), line)
    return Span(first, 0, *end(written_case(source, case).body[-1]))


def unreachable(source: str, case: ast.match_case) -> CompileError:
    fix = Fix("remove the case", Applicability.SAFE, (Edit(case_span(source, case), "", Fit.WHOLE_LINES),))
    return error_at(
        case.pattern, Code.UNREACHABLE_PATTERN, "this case can never run: the cases before it match all it matches", fix
    )


def closing_call(source: str, m: ast.Match) -> tuple[ast.stmt, ast.expr] | None:
    written = next((n for n in walk(ast.parse(source)) if isinstance(n, ast.Match) and start(n) == start(m)), m)
    last = written.cases[-1].body[0]
    given = never_given(last) if len(written.cases) > len(m.cases) else None
    return None if given is None else (last, given)


def not_covered(source: str, m: ast.Match, witness: str) -> CompileError:
    closing = closing_call(source, m) if witness == "_" else None
    if closing is not None:
        fix = Fix("raise there, as any other value arrives in it", Applicability.UNSAFE, (raised_in_place(*closing),))
        return error_at(m.subject, Code.NON_EXHAUSTIVE_MATCH, "the cases do not cover every value", fix)
    on = goes_on_after(source, m.subject)
    runs, does = ("pass", "does nothing") if on else ("raise NotImplementedError", "raises")
    edit = Edit(case_span(source, m.cases[-1]), f"case {witness}:{INNER_LINE}{runs}", Fit.LINE_AFTER)
    fix = Fix(f"add `case {witness}:` that {does}", Applicability.UNSAFE, (edit,))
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


def caught_class(p: ast.pattern, cls: str) -> CompileError:
    return error_at(
        p,
        Code.UNSUPPORTED_SYNTAX,
        f"a `{cls}` pattern on an `Exception` tests the class of a caught exception, which is not supported yet",
        help_only(f"test it with `if isinstance(..., {cls}):`, where the fields can be read"),
    )


def check_match(cx: FnCtxt, matched: Matched) -> None:
    m, space = matched.node, Space(cx.enums, cx.classes)
    t = NONE if matched.subject is None else expr(cx, matched.subject, None, Mode.READ)
    rows: list[Row] = []
    cx.in_tuple = 0
    key = None if matched.subject is None else path_key(cx, matched.subject)
    for case in m.cases:
        if case is m.cases[-1] and matched.otherwise is not None and matched.subject is not None and key is not None:
            left = class_left(cx, rows, t, matched.subject, space)
            cx.otherwise[matched.otherwise] = reaching(rows, t, key, space) if left is None else {key: left}
        p = pattern_of(cx, case.pattern, t)
        if not useful(rows, [p], [t], space):
            raise unreachable(cx.errors.text_at(m), case)
        if case.guard is None:
            rows.append([p])
    witness = missing(rows, [t], space)
    if witness is not None:
        raise not_covered(cx.errors.text_at(m), m, space.shown(witness[0], t))


def pattern_of(cx: FnCtxt, p: ast.pattern, t: Type) -> Pat:
    return PATTERNS[type(p)](cx, p, t)


def pattern_MatchAs(cx: FnCtxt, p: ast.MatchAs, t: Type) -> Pat:
    return WILD if p.pattern is None else pattern_of(cx, p.pattern, t)


def pattern_MatchOr(cx: FnCtxt, p: ast.MatchOr, t: Type) -> Pat:
    return Pat(alts=tuple(pattern_of(cx, alt, t) for alt in p.patterns))


def member_pattern(cx: FnCtxt, p: ast.pattern, t: Type, inner: Callable[[Type], Pat], cls: str) -> Pat:
    if isinstance(t, OptT):
        return Pat(PRESENT, (member_pattern(cx, p, t.inner, inner, cls),))
    i = union_member(t, cls) if isinstance(t, UnionT) else None
    if not isinstance(t, UnionT) or i is None:
        return inner(t)
    narrows = isinstance(p, ast.MatchSequence | ast.MatchClass)
    if narrows and cx.in_tuple:
        raise on_tuple_item(p, f"this pattern tests which of {show(t)} the value holds")
    fits = [k for k, m in enumerate(t.members) if narrows and cls in runtime_lineage(m)] or [i]
    pats = [Pat(("variant", k), (inner(t.members[k]),)) for k in fits]
    return pats[0] if len(pats) == 1 else Pat(alts=tuple(pats))


def pattern_MatchSingleton(cx: FnCtxt, p: ast.MatchSingleton, t: Type) -> Pat:
    if p.value is None and isinstance(t, OptT):
        return Pat(ABSENT)
    union = present(t)
    mixed = p.value is not None and isinstance(union, UnionT) and bool(number_pairs(union))
    if t == JSONV or mixed:
        return null_pattern(p, "an `Any`" if t == JSONV else show(t))
    return member_pattern(cx, p, t, partial(singleton_pattern, p, t), "bool")


def singleton_pattern(p: ast.MatchSingleton, t: Type, inner: Type) -> Pat:
    if p.value is None or inner != BOOL:
        raise mismatched(p, f"`{p.value}`", t)
    return Pat(("bool", p.value))


def pattern_MatchValue(cx: FnCtxt, p: ast.MatchValue, t: Type) -> Pat:
    hint = present(t)
    found = expr(cx, p.value, None if isinstance(hint, UnionT) or hint == JSONV else hint, Mode.READ)
    return member_pattern(cx, p, t, partial(literal_pattern, p, t, found), runtime_class(found))


def null_pattern(p: ast.MatchSingleton, subject: str) -> Pat:
    if p.value is None:
        return Pat(NULL)
    raise error_at(
        p,
        Code.UNSUPPORTED_SYNTAX,
        f"`case {p.value}` on {subject} is not supported yet, as `1 == True` would match it too",
        help_only("match `bool(flag)` and test `flag`"),
    )


def literal_pattern(p: ast.MatchValue, t: Type, found: Type, inner: Type) -> Pat:
    if inner == JSONV and found in LITERALS:
        return Pat(("kind", runtime_class(found)), (Pat(("value", source_text(p.value))),))
    if found != inner or (inner not in LITERALS and not isinstance(inner, EnumT)):
        raise mismatched(p, f"a pattern of type {show(found)}", t)
    if isinstance(inner, EnumT) and isinstance(p.value, ast.Attribute):
        return Pat(("member", p.value.attr))
    return Pat(("value", source_text(p.value)))


def pattern_MatchSequence(cx: FnCtxt, p: ast.MatchSequence, t: Type) -> Pat:
    if t == JSONV:
        raise error_at(
            p,
            Code.UNSUPPORTED_SYNTAX,
            "a sequence pattern on an `Any` is not supported yet",
            help_only("match `list()` and read the items in the case"),
        )
    return member_pattern(cx, p, t, partial(sequence_pattern, cx, p, t), "tuple")


def sequence_pattern(cx: FnCtxt, p: ast.MatchSequence, t: Type, inner: Type) -> Pat:
    size = len(p.patterns)
    counted = isinstance(inner, ListT | VarTupleT)
    held = (inner.elem,) * size if counted else parts_of(inner) if sequenced(inner) else ()
    if len(held) != size or not (counted or sequenced(inner)):
        raise mismatched(p, f"a sequence pattern of {size} items", t)
    cx.in_tuple += 1
    items = tuple(pattern_of(cx, item, e) for item, e in zip(p.patterns, held, strict=True))
    cx.in_tuple -= 1
    return Pat(("items", size) if counted else TUPLE, items)


def pattern_MatchClass(cx: FnCtxt, p: ast.MatchClass, t: Type) -> Pat:
    assert isinstance(p.cls, ast.Name)
    cls, union = instance_named(cx, p.cls.id, t, p) or p.cls.id, present(t)
    lineage = Space(cx.enums, cx.classes).lineage(cls) if cls in cx.classes else []
    for m in union.members if isinstance(union, UnionT) else []:
        if isinstance(m, ClassT | DynT) and m.name in lineage[1:]:
            raise error_at(
                p,
                Code.UNSUPPORTED_SYNTAX,
                f"a `{cls}` pattern on {show(t)} tests the member and then its subclass, which is not supported yet",
                help_only(f"match `{m.name}()` here and its subclasses in a `match` of its own"),
            )
    return member_pattern(cx, p, t, partial(class_pattern, cx, p, cls, t), cls)


def fields_given(cx: FnCtxt, p: ast.MatchClass, cls: str, declared: dict[str, Type]) -> dict[str, Pat]:
    given: dict[str, Pat] = {}
    for name, item in zip(p.kwd_attrs, p.kwd_patterns, strict=True):
        if name not in declared:
            raise error_at(p, Code.INVALID_PATTERN, f"`{cls}` has no field `{name}`")
        given[name] = pattern_of(cx, item, declared[name])
    return given


def kind_pattern(cx: FnCtxt, p: ast.MatchClass, cls: str) -> Pat:
    whole = pattern_of(cx, p.patterns[0], KIND_TYPES[cls]) if p.patterns else WILD
    exact = Pat(("kind", cls), () if cls in TABLES else (whole,))
    return Pat(alts=(exact, Pat(("kind", "bool"), (WILD,)))) if cls == "int" and whole == WILD else exact


def class_pattern(cx: FnCtxt, p: ast.MatchClass, cls: str, t: Type, inner: Type) -> Pat:
    space = Space(cx.enums, cx.classes)
    if cls in BUILTIN_CLASSES or cls in cx.libraries.types:
        if inner == JSONV and cls in KIND_TYPES:
            return kind_pattern(cx, p, cls)
        if cls not in runtime_lineage(inner):
            raise mismatched(p, f"`{cls}()`", t)
        return pattern_of(cx, p.patterns[0], inner) if p.patterns else WILD
    if cls in cx.record_nodes:
        if not (isinstance(inner, NamedT) and inner.name == cls):
            raise mismatched(p, f"a `{cls}` pattern", t)
        cx.in_tuple += 1
        given = fields_given(cx, p, cls, dict(zip(inner.names, inner.elems, strict=True)))
        cx.in_tuple -= 1
        return Pat(TUPLE, tuple(given.get(n, WILD) for n in inner.names))
    if inner == EXCEPTION and cls in cx.module.thrown.bases:
        raise caught_class(p, cls)
    every = space.constructors(inner) if isinstance(inner, ClassT | DynT) else None
    covered = [c for c in every or [] if cls in space.lineage(str(c[1]))]
    if not covered:
        raise mismatched(p, f"a `{cls}` pattern", t)
    if cx.in_tuple and len(covered) < len(every or []):
        raise on_tuple_item(p, f"a `{cls}` pattern tests the object's class")
    given = fields_given(cx, p, cls, cx.classes[cls].fields)
    alts = tuple(Pat(c, tuple(given.get(n, WILD) for n in cx.classes[str(c[1])].fields)) for c in covered)
    return alts[0] if len(alts) == 1 else Pat(alts=alts)


PATTERNS: dict[type[ast.pattern], Callable[..., Pat]] = {
    ast.MatchAs: pattern_MatchAs,
    ast.MatchClass: pattern_MatchClass,
    ast.MatchOr: pattern_MatchOr,
    ast.MatchSequence: pattern_MatchSequence,
    ast.MatchSingleton: pattern_MatchSingleton,
    ast.MatchValue: pattern_MatchValue,
}
