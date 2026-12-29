import ast
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.lowering.unpacking import Reads, compared
from typethon.middle.function_names import MATCH_SUBJECT
from typethon.syntax.annotation_parts import named_base
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name
from typethon.syntax.declarations import field_name
from typethon.syntax.expressions import impure, leaves
from typethon.syntax.names import read_names
from typethon.syntax.new_nodes import assigning, called, conjunction, deleting, loaded, store_name
from typethon.syntax.scopes import (
    Bound,
    Comprehension,
    bound_in,
    bound_within,
    comprehension_targets,
    inner_parts,
    parameter_names,
)
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import Transformer, children, copied, walk
from typethon.validate.class_shape import MATCHED, is_field, methods_of
from typethon.validate.dataclass_shape import is_keyword_only
from typethon.validate.function_rules import declared_global

UNSUPPORTED_PATTERNS = {
    "MatchMapping": "a mapping pattern is not supported yet; look the keys up with `in` and `get`",
    "MatchStar": "a starred pattern is not supported yet; match `case xs if len(xs) > 1:` and read `xs[1:]`",
}
Binding = tuple[str, ast.expr, ast.pattern]
Matching = dict[str, list[str] | None]


@dataclass(frozen=True)
class Matched:
    node: ast.Match
    subject: ast.expr | None
    otherwise: ast.If | None = None


def element(at: Callable[[], ast.expr], index: int, node: ast.AST) -> ast.expr:
    return placed(ast.Subscript(at(), ast.Constant(index), ast.Load()), node)


def attribute(at: Callable[[], ast.expr], name: str, node: ast.AST) -> ast.expr:
    return placed(ast.Attribute(at(), name, ast.Load()), node)


@dataclass
class ClassPatterns:
    match_args: Matching
    tests: set[ast.Call]
    builtin: tuple[str, ...]

    def keywords(self, p: ast.MatchClass, cls: str) -> list[tuple[str, ast.pattern]]:
        names = self.match_args[cls]
        if p.patterns and names is None:
            raise error_at(
                p,
                Code.INVALID_PATTERN,
                f"`{cls}` has no `__match_args__`, which only `@dataclass` writes, so its pattern takes no positions",
                help_only(f"name the fields, like `{cls}(field=...)`"),
            )
        if len(p.patterns) > len(names or []):
            raise error_at(p, Code.INVALID_PATTERN, f"`{cls}` takes at most {len(names or [])} positional patterns")
        attrs = [*(names or [])[: len(p.patterns)], *p.kwd_attrs]
        repeated = next((a for k, a in enumerate(attrs) if a in attrs[:k]), None)
        if repeated is not None:
            raise error_at(p, Code.INVALID_PATTERN, f"the pattern matches `{cls}.{repeated}` twice")
        p.kwd_attrs, p.kwd_patterns, p.patterns = attrs, [*p.patterns, *p.kwd_patterns], []
        return list(zip(attrs, p.kwd_patterns, strict=True))


def whole_value(p: ast.MatchClass, cls: str) -> ast.pattern:
    if p.kwd_patterns or len(p.patterns) > 1:
        raise error_at(
            p,
            Code.INVALID_PATTERN,
            f"`{cls}(...)` takes at most one pattern in parentheses, which matches the whole value",
            help_only(f"write `{cls}(name)` to capture the value, or compare it in a guard"),
        )
    return p.patterns[0] if p.patterns else placed(ast.MatchAs(), p)


class PatternLowering:
    def __init__(self, subject: ast.expr, classes: ClassPatterns) -> None:
        self.subject = subject
        self.classes = classes
        self.copies: list[ast.expr] = []

    def access(self) -> ast.expr:
        self.copies.append(copied(self.subject))
        return self.copies[-1]

    def lower(self, p: ast.pattern, at: Callable[[], ast.expr]) -> tuple[list[ast.expr], list[Binding]]:
        kind = type(p).__name__
        if kind in UNSUPPORTED_PATTERNS:
            raise error_at(p, Code.UNSUPPORTED_SYNTAX, UNSUPPORTED_PATTERNS[kind])
        return getattr(self, f"lower_{kind}")(p, at)

    def lower_MatchValue(self, p: ast.MatchValue, at: Callable[[], ast.expr]) -> tuple[list[ast.expr], list[Binding]]:
        return [compared(at(), ast.Eq(), p.value, p)], []

    def lower_MatchSingleton(
        self, p: ast.MatchSingleton, at: Callable[[], ast.expr]
    ) -> tuple[list[ast.expr], list[Binding]]:
        op = ast.Is() if p.value is None else ast.Eq()
        return [compared(at(), op, placed(ast.Constant(p.value), p), p)], []

    def lower_MatchAs(self, p: ast.MatchAs, at: Callable[[], ast.expr]) -> tuple[list[ast.expr], list[Binding]]:
        tests, binds = ([], []) if p.pattern is None else self.lower(p.pattern, at)
        return tests, binds if p.name is None else [*binds, (p.name, at(), p)]

    def lower_MatchOr(self, p: ast.MatchOr, at: Callable[[], ast.expr]) -> tuple[list[ast.expr], list[Binding]]:
        options: list[ast.expr] = []
        for alternative in p.patterns:
            tests, binds = self.lower(alternative, at)
            if binds:
                raise error_at(
                    binds[0][2],
                    Code.UNSUPPORTED_SYNTAX,
                    "a pattern joined by `|` cannot bind a name yet",
                    help_only("write one case per alternative"),
                )
            options.append(conjunction(tests, alternative))
        return [placed(ast.BoolOp(ast.Or(), options), p)], []

    def class_test(self, p: ast.pattern, at: Callable[[], ast.expr], cls: str) -> ast.Call:
        test = called("isinstance", [at(), loaded(cls, p)], p)
        self.classes.tests.add(test)
        return test

    def lower_MatchClass(self, p: ast.MatchClass, at: Callable[[], ast.expr]) -> tuple[list[ast.expr], list[Binding]]:
        if not isinstance(p.cls, ast.Name) or p.cls.id not in (*self.classes.match_args, *self.classes.builtin):
            raise error_at(
                p.cls,
                Code.UNSUPPORTED_SYNTAX,
                "a class pattern names a builtin type or a class the program defines",
                help_only("compare the value in a guard, like `case x if x > 0:`"),
            )
        test = self.class_test(p, at, p.cls.id)
        tests: list[ast.expr] = [test]
        binds: list[Binding] = []
        if p.cls.id in self.classes.builtin:
            whole = self.lower(whole_value(p, p.cls.id), at)
            return [test, *whole[0]], whole[1]
        for name, item in self.classes.keywords(p, p.cls.id):
            more_tests, more_binds = self.lower(item, partial(attribute, at, name, item))
            tests += more_tests
            binds += more_binds
        return tests, binds

    def lower_MatchSequence(
        self, p: ast.MatchSequence, at: Callable[[], ast.expr]
    ) -> tuple[list[ast.expr], list[Binding]]:
        size = compared(called("len", [at()], p), ast.Eq(), placed(ast.Constant(len(p.patterns)), p), p)
        tests: list[ast.expr] = [self.class_test(p, at, "tuple"), size]
        binds: list[Binding] = []
        for index, item in enumerate(p.patterns):
            more_tests, more_binds = self.lower(item, partial(element, at, index, item))
            tests += more_tests
            binds += more_binds
        return tests, binds


class MatchRewriter(Transformer):
    def __init__(
        self, fresh: Callable[[], str], matches: dict[ast.If, Matched], classes: ClassPatterns, reads: Reads
    ) -> None:
        self.fresh = fresh
        self.reads = reads
        self.matches = matches
        self.classes = classes
        self.apart = set[str]()
        self.caught = False

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        if any(isinstance(n, ast.Match) for n in walk(node)):
            self.apart |= read_apart(node) | declared_global(node)
            self.caught |= bool(declared_global(node)) or any(isinstance(n, ast.Try) for n in walk(node))
        return self.generic_visit(node)

    def binds_first(self, case: ast.match_case) -> bool:
        if case.guard is None or not self.caught:
            return False
        computed = any(isinstance(n, ast.BinOp | ast.Subscript) for n in walk(case.guard))
        return computed or not self.reads.settled(case.guard)

    def gives_new(self, e: ast.expr) -> bool:
        built = all(called_name(leaf) in self.classes.match_args for leaf in leaves(e))
        return built or isinstance(e, ast.Call | ast.Await)

    def visit_Match(self, node: ast.Match) -> list[ast.stmt]:
        self.generic_visit(node)
        before: list[ast.stmt] = []
        made = self.gives_new(node.subject)
        guards = [case.guard for case in node.cases if case.guard is not None]
        inner = set[str]().union(*(names for g in guards for names in bound_in(g)))
        read = read_names(node.subject)
        changed = any(changes_subject(case, read) for case in node.cases)
        apart = changed or any(impure(g) for g in guards) or not inner.isdisjoint(read)
        if apart or not self.reads.repeatable(node.subject):
            temp = f"{MATCH_SUBJECT}{self.fresh()}"
            before.append(placed(ast.Assign([store_name(temp, node.subject)], node.subject), node))
            node.subject = loaded(temp, node.subject)
        first = [self.binds_first(case) for case in node.cases]
        lowering = PatternLowering(node.subject, self.classes)
        arms = [arm(lowering, case, made) for case in node.cases]
        orelse: list[ast.stmt] = []
        if len(arms) > 1 and node.cases[-1].guard is None:
            orelse = arms.pop()[1]
        ifs = [placed(ast.If(test, body, []), test) for test, body in arms]
        early = [missed(lowering, c, self.apart) if bound else [] for c, bound in zip(node.cases, first, strict=True)]
        after = [*([*given, test] for given, test in zip(early[1:], ifs[1:], strict=False)), orelse]
        for outer, case, bound, rest in zip(ifs, node.cases, first, after, strict=False):
            outer.orelse = rest if bound else [*missed(lowering, case, self.apart), *rest]
        chain = [*early[0], ifs[0]]
        for s in chain:
            ast.fix_missing_locations(s)
        kept = {id(n) for n in walk(ifs[0])}
        subject = next((c for c in lowering.copies if id(c) in kept), None)
        head = next(s for s in chain if isinstance(s, ast.If))
        self.matches[head] = Matched(node, subject, ifs[-1] if orelse else None)
        return [*before, *chain]


def changes_subject(case: ast.match_case, read: set[str]) -> bool:
    captured = read & bound_within(case.pattern)[Bound.CAPTURED]
    return len(captured) > (1 if case.guard is None else 0)


def scope_start(node: Comprehension | ast.Lambda) -> tuple[ast.AST, set[str]]:
    if isinstance(node, ast.Lambda):
        return node.args, parameter_names(node.args)
    return node.generators[0].iter, comprehension_targets(node)


def read_apart(node: ast.AST, captured: frozenset[str] = frozenset()) -> set[str]:
    if isinstance(node, ast.Name):
        return {node.id} - captured if isinstance(node.ctx, ast.Load) else set()
    if isinstance(node, ast.AugAssign):
        return read_apart(node.value, captured) | (read_names(node.target) - captured)
    if isinstance(node, Comprehension | ast.Lambda):
        outside, bound = scope_start(node)
        inside = (read_apart(part, captured | bound) for part in inner_parts(node))
        return read_apart(outside, captured).union(*inside)
    if isinstance(node, ast.match_case):
        captured |= bound_within(node.pattern)[Bound.CAPTURED]
    return set[str]().union(*(read_apart(child, captured) for child in children(node)))


def missed(lowering: PatternLowering, case: ast.match_case, apart: set[str]) -> list[ast.stmt]:
    if case.guard is None or apart.isdisjoint(bound_within(case.pattern)[Bound.CAPTURED]):
        return []
    tests, binds = lowering.lower(copied(case.pattern), lowering.access)
    stores: list[ast.stmt] = [assigning(name, value, node) for name, value, node in binds if name in apart]
    return [placed(ast.If(conjunction(tests, case.pattern), stores, []), case.pattern)] if tests else stores


def arm(lowering: PatternLowering, case: ast.match_case, made: bool) -> tuple[ast.expr, list[ast.stmt]]:
    tests, binds = lowering.lower(case.pattern, lowering.access)
    if case.guard is not None:
        tests.append(Replaced({name: value for name, value, _ in binds}).visit(case.guard))
    read = read_names(lowering.subject)
    last = sorted(binds, key=lambda bound: bound[0] in read)
    stores: list[ast.stmt] = [assigning(name, value, node) for name, value, node in last]
    if made and isinstance(lowering.subject, ast.Name):
        stores.append(deleting(lowering.subject.id, case.pattern))
    return conjunction(tests, case.pattern), [*stores, *case.body]


def match_args(cls: ast.ClassDef, above: Matching) -> list[str] | None:
    written = next((m.body[0] for m in methods_of([cls]) if m.name == MATCHED), None)
    if isinstance(written, ast.Return) and isinstance(written.value, ast.Tuple):
        return [e.value for e in written.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    if not cls.decorator_list:
        return above.get(named_base(cls.bases[0]) or "") if cls.bases else None
    return [field_name(item) for item in cls.body if is_field(item) and not is_keyword_only(item)]


def matched_names(classes: list[ast.ClassDef]) -> Matching:
    found: Matching = {}
    for cls in classes:
        found[cls.name] = match_args(cls, found)
    return found
