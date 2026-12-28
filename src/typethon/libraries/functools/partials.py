import ast
from dataclasses import dataclass
from typing import Any

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    INNER_LINE,
    Applicability,
    CompileError,
    Diagnostics,
    Fix,
    error_at,
    help_only,
    replaced,
)
from typethon.libraries.functools.uses import MODULE, PARTIAL, Function, Uses, is_partial
from typethon.middle.function_names import public
from typethon.resolve.rebound import changing_reads
from typethon.syntax.arguments import fixed_parameters, only_positional, positional_defaults
from typethon.syntax.astutil import placed, relocated, tree_text, write_as
from typethon.syntax.calls import calls_within, starred
from typethon.syntax.expressions import impure, is_literal
from typethon.syntax.import_forms import imports_module, unfold_imports
from typethon.syntax.made_names import MADE
from typethon.syntax.names import read_names, untaken
from typethon.syntax.new_nodes import KeptValues, lambda_of, loaded, part_of
from typethon.syntax.scopes import Bound, Scope, names_held_in
from typethon.syntax.walk import Transformer, copied, visited

VALUE = "$partial"
UNKNOWN = (
    "`{name}` is `partial` of a function whose parameters are not known here, "
    "and a place that uses it does not say how many arguments it gives"
)
DEFINE = "define it: `def {name}(...)` that returns the call with what it is given"
Swaps = dict[ast.AST, ast.AST | list[ast.stmt]]


def partial_call(node: ast.Call, params: list[str]) -> ast.Call:
    given = [*node.args[1:], *(ast.Name(p, ast.Load()) for p in params)]
    return ast.Call(node.args[0], given, node.keywords)


def left_over(target: ast.FunctionDef | ast.AsyncFunctionDef, node: ast.Call) -> int | None:
    held = positional_defaults(target.args)
    named_given = {kw.arg for kw in node.keywords}
    if (
        not only_positional(target.args)
        or len(node.args) - 1 > len(held)
        or not named_given <= {p.arg for p, _ in held}
    ):
        return None
    needed = [p.arg not in named_given and default is None for p, default in held[len(node.args) - 1 :]]
    return sum(needed) if needed == sorted(needed, reverse=True) else None


def written_out(call: ast.Call) -> bool:
    return not starred(call.args) and all(k.arg is not None for k in call.keywords)


@dataclass
class Meant:
    function: ast.expr
    args: list[ast.expr]
    keywords: list[ast.keyword]

    def called(self, args: list[ast.expr], keywords: list[ast.keyword], at: ast.AST) -> ast.Call:
        given = {k.arg: k for k in keywords}
        bound = [given.pop(k.arg, None) or copied(k) for k in self.keywords]
        rest = [k for k in keywords if k not in bound]
        return placed(ast.Call(copied(self.function), [*map(copied, self.args), *args], [*bound, *rest]), at)


class Swapping(Transformer):
    def __init__(self, swaps: Swaps) -> None:
        self.swaps = swaps

    def visit(self, node: ast.AST) -> Any:  # noqa: ANN401
        made = self.swaps.pop(node, None)
        if made is None:
            return super().visit(node)
        if not isinstance(made, list):
            return self.visit(made)
        steps: list[ast.AST] = [*made]
        return visited(steps, self.visit)


class Partials:
    def __init__(self, tree: ast.Module, errors: Diagnostics, executable: bool) -> None:
        self.errors = errors
        self.executable = executable
        self.uses = Uses(tree)
        self.inside = KeptValues(VALUE, errors.shown)
        self.outside = KeptValues(f"{MADE}{PARTIAL}", errors.shown)
        self.changing = changing_reads(tree)
        self.partials = [c for c in calls_within(tree) if is_partial(c)]
        self.swaps: Swaps = {}
        self.hidden: set[str] = set()

    def run(self) -> Swaps:
        settled: set[ast.AST] = set()
        for scope, name, statements in self.uses.assigned(is_partial):
            done = True
            with self.errors.within():
                done = self.assigned(scope, name, statements)
            settled |= {s.value for s in statements} if done else set()
        for call in self.partials:
            if call not in settled:
                self.passed(call)
        return self.swaps

    def kept_at(self, node: ast.AST) -> KeptValues:
        return self.outside if self.uses.function_around(node) is None else self.inside

    def stands(self, e: ast.expr) -> bool:
        inner = names_held_in(e) if isinstance(e, ast.Lambda) else set[str]()
        return self.uses.is_steady(e) and self.hidden.isdisjoint(read_names(e) - inner)

    def bound(self, e: ast.expr) -> ast.expr:
        return e if self.stands(e) else self.kept_at(e).held(e)

    def positional(self, e: ast.expr) -> ast.expr:
        if not isinstance(e, ast.Starred):
            return self.bound(e)
        items = placed(ast.List([e], ast.Load()), e)
        return placed(ast.Starred(self.kept_at(e).held(items), ast.Load()), e)

    def keyword(self, k: ast.keyword) -> ast.keyword:
        if k.arg is not None:
            return placed(ast.keyword(k.arg, self.bound(k.value)), k)
        table = placed(ast.Dict([None], [k.value]), k.value)
        return placed(ast.keyword(None, self.kept_at(k).held(table)), k)

    def is_named(self, function: ast.expr) -> bool:
        if isinstance(function, ast.Name):
            return self.stands(function)
        owner = function.value if isinstance(function, ast.Attribute) else None
        return owner is not None and (self.uses.is_module(owner) or self.uses.definition(owner) is not None)

    def owner(self, function: ast.expr) -> ast.expr:
        if not isinstance(function, ast.Attribute) or function.attr in self.uses.stored or self.is_named(function):
            return function
        return function.value

    def meaning(self, call: ast.Call) -> Meant:
        function = call.args[0]
        owner = self.owner(function)
        if isinstance(function, ast.Attribute) and owner is not function:
            function = part_of(self.bound(owner), function.attr, function)
        elif not self.is_named(function):
            function = self.bound(function)
        return Meant(function, [self.positional(a) for a in call.args[1:]], [self.keyword(k) for k in call.keywords])

    def worked_out(self, call: ast.Call) -> list[ast.expr]:
        function = call.args[0]
        given = [] if self.is_named(function) else [self.owner(function)]
        return [*given, *call.args[1:], *(k.value for k in call.keywords)]

    def fits(self, call: ast.Call, statement: ast.stmt, read: ast.Name) -> bool:
        given = self.uses.given(read)
        if given is None or not self.uses.follows(statement, read):
            return False
        if isinstance(given, ast.Call) and call.keywords:
            names = {k.arg for k in call.keywords}
            again = any(k.arg in names for k in given.keywords)
            if any(k.arg is None for k in given.keywords) or (again and any(impure(k.value) for k in given.keywords)):
                return False
        steady = [e for e in self.worked_out(call) if self.uses.is_steady(e)]
        named = call.args[:1] if self.is_named(call.args[0]) else []
        return all(self.uses.means_the_same(e, read) for e in [*named, *steady])

    def assigned(self, scope: Scope, name: str, statements: list[ast.Assign]) -> bool:
        reads, sites = self.uses.reads_of(scope, name), scope.sites[name]
        top = isinstance(scope.node, ast.Module)
        offered = top and not self.executable and public(name)
        if reads is not None and len(sites) == 1 and not offered and self.inlined(name, statements[0], reads):
            return True
        if name in scope.names(Bound.PARAMETER):
            return False
        if len(sites) == 1 and self.defined(name, statements[0], top):
            return True
        if any(self.uses.signature(self.partial_of(s).args[0]) is not None for s in statements):
            return False
        return self.without_arguments(name, statements, reads or [], top)

    def partial_of(self, statement: ast.Assign) -> ast.Call:
        assert isinstance(statement.value, ast.Call)
        return statement.value

    def inlined(self, name: str, statement: ast.Assign, reads: list[ast.Name]) -> bool:
        call = self.partial_of(statement)
        if not written_out(call) or not all(self.fits(call, statement, read) for read in reads):
            return False
        kept, meant = self.kept_at(statement), self.meaning(call)
        alone = isinstance(self.uses.parents[statement], ast.Module)
        nothing: list[ast.stmt] = [] if alone else [placed(ast.Pass(), statement)]
        self.swaps[statement] = kept.taken() or nothing
        for read in reads:
            given = self.uses.given(read)
            if isinstance(given, ast.Call):
                made = meant.called(given.args, given.keywords, given)
                write_as(made, given)
                self.swaps[given] = made
            elif given is not None:
                self.swaps[read] = self.function_of(meant, given, name, read)
        return True

    def function_of(self, meant: Meant, count: int, shown: str, at: ast.expr) -> ast.Lambda:
        params = [f"{VALUE}_{i}" for i in range(count)]
        self.errors.shown |= dict.fromkeys(params, shown)
        made = lambda_of(at, params, meant.called([loaded(p, at) for p in params], [], at))
        write_as(made, at)
        return made

    def count_left(self, call: ast.Call) -> int | None:
        count, found = self.uses.arity(call), self.uses.signature(call.args[0])
        given = [*call.args[1:], *(k.value for k in call.keywords)]
        plain = all(is_literal(e) or isinstance(e, ast.Name) for e in given)
        if count is not None or found is None or found[1] or not plain or self.changing.isdisjoint(given):
            return count
        return left_over(found[0], call)

    def steps_from(self, statement: ast.stmt | None) -> list[ast.stmt] | None:
        steps = None if statement is None else self.swaps.get(statement, [statement])
        return steps if isinstance(steps, list) and statement in steps else None

    def passed(self, call: ast.Call) -> None:
        count = self.count_left(call)
        if count is None or not written_out(call) or self.uses.in_class_body(call):
            return
        moved = not all(map(self.uses.is_steady, self.worked_out(call)))
        before = self.uses.hoisted_before(call) if moved else None
        later = self.steps_from(before)
        if moved and later is None:
            return
        kept, meant = self.kept_at(call), self.meaning(call)
        self.swaps[call] = self.function_of(meant, count, PARTIAL, call)
        if before is not None and later is not None:
            self.swaps[before] = [*kept.taken(), *later]

    def defined(self, name: str, statement: ast.Assign, top: bool) -> bool:
        call = self.partial_of(statement)
        function, skipped = self.uses.signature(call.args[0]) or (None, 0)
        if not isinstance(function, Function) or not only_positional(function.args) or not written_out(call):
            return False
        params = self.left(statement, call, (function.args.args[skipped:], function.args.defaults))
        self.swaps[statement] = self.definition(name, params, statement, function, top)
        return True

    def definition(
        self, name: str, params: ast.arguments, statement: ast.Assign, target: Function | None, top: bool
    ) -> list[ast.stmt]:
        self.hidden = {p.arg for p in fixed_parameters(params)}
        kept, meant = self.kept_at(statement), self.meaning(self.partial_of(statement))
        self.hidden = set()
        given: list[ast.expr] = [loaded(p.arg, statement) for p in params.args]
        named_given = [placed(ast.keyword(p.arg, loaded(p.arg, statement)), statement) for p in params.kwonlyargs]
        made = meant.called(given, named_given, statement.value)
        waits = isinstance(target, ast.AsyncFunctionDef)
        body: list[ast.stmt] = [placed(ast.Return(placed(ast.Await(made), made) if waits else made), statement)]
        returns, contract = (None, None) if target is None or not top else (copied(target.returns), target.type_comment)
        kind = ast.AsyncFunctionDef if waits else ast.FunctionDef
        node = kind(name, params, body, [], returns, contract, type_params=[])
        write_as(placed(node, statement), statement)
        return [*kept.taken(), node]

    def left(self, node: ast.Assign, call: ast.Call, target: tuple[list[ast.arg], list[ast.expr]]) -> ast.arguments:
        args, defaults = target
        given = {kw.arg for kw in call.keywords} | self.uses.redefined(call.args[0])
        filled = [None] * (len(args) - len(defaults)) + list(defaults)
        rest = list(zip(args, filled, strict=True))[len(call.args) - 1 :]
        at = next((i for i, (arg, _) in enumerate(rest) if arg.arg in given), len(rest))
        later = [(arg, default) for arg, default in rest[at:] if arg.arg not in given]
        first = [default for _, default in rest[:at] if default is not None]
        made = ast.arguments(
            [], [a for a, _ in rest[:at]], None, [a for a, _ in later], [d for _, d in later], None, first
        )
        return relocated(copied(made), node)

    def without_arguments(self, name: str, statements: list[ast.Assign], reads: list[ast.Name], top: bool) -> bool:
        places = [self.uses.given(read) for read in reads]
        calls = [g for g in places if isinstance(g, ast.Call)]
        if top or any(c.args or c.keywords for c in calls) or any(isinstance(g, int) and g for g in places):
            raise self.unknown(name, statements, calls)
        if len(statements) == 1:
            nothing = ast.arguments([], [], None, [], [], None, [])
            self.swaps[statements[0]] = self.definition(name, nothing, statements[0], None, top)
            return True
        for statement in statements:
            kept, meant = self.kept_at(statement), self.meaning(self.partial_of(statement))
            value = self.function_of(meant, 0, name, statement.value)
            self.swaps[statement] = [*kept.taken(), placed(ast.Assign(statement.targets, value), statement)]
        return True

    def unknown(self, name: str, statements: list[ast.Assign], calls: list[ast.Call]) -> CompileError:
        statement, call = statements[0], self.partial_of(statements[0])
        text = UNKNOWN.format(name=name)
        counts = {len(c.args) for c in calls}
        if len(statements) != 1 or len(counts) != 1 or any(c.keywords for c in calls):
            return error_at(call, Code.UNSUPPORTED_SYNTAX, text, help_only(DEFINE.format(name=name)))
        if not all(map(self.uses.is_steady, self.worked_out(call))):
            advice = f"{DEFINE.format(name=name)}, and keep each value it holds in a variable before it"
            return error_at(call, Code.UNSUPPORTED_SYNTAX, text, help_only(advice))
        taken = {name, *read_names(call)}
        params = [untaken("value", taken) for _ in range(counts.pop())]
        made = tree_text(partial_call(call, params))
        written = f"def {name}({', '.join(params)}):{INNER_LINE}return {made}"
        fix = Fix(f"define `{name}` with `def`", Applicability.UNSAFE, (replaced(statement, written),))
        return error_at(call, Code.UNSUPPORTED_SYNTAX, text, fix)


def nest_partials(tree: ast.Module, errors: Diagnostics, executable: bool) -> None:
    if not imports_module(tree, MODULE):
        return
    unfold_imports(tree, MODULE, (PARTIAL,), errors)
    swaps = Partials(tree, errors, executable).run()
    errors.settle(tree)
    Swapping(swaps).visit(tree)
