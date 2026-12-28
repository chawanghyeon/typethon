import ast
import builtins
from collections.abc import Collection
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    Diagnostics,
    Edit,
    Fix,
    Note,
    Span,
    error_at,
    error_in,
    help_only,
    span_of,
)
from typethon.libraries.fastapi.params import Function, Unit, unit_of
from typethon.libraries.fastapi.serving import does_more, served_from
from typethon.middle.contracts import SAID, around, type_advice
from typethon.middle.program import Unfolded
from typethon.middle.types import Mode
from typethon.resolve.project_rename import own_name
from typethon.syntax.annotation_parts import present_members
from typethon.syntax.arguments import Bound, Parameters, bind, keyword_defaults, positional_defaults
from typethon.syntax.astutil import placed, rank_statements, source_at, source_text
from typethon.syntax.calls import calls_within, sole_argument, starred
from typethon.syntax.contracts import INOUT, OWN, contract_of, mode_of
from typethon.syntax.declarations import definition_names
from typethon.syntax.expressions import is_literal, named
from typethon.syntax.flow import has_yield
from typethon.syntax.imports import imports_in
from typethon.syntax.names import names_of, read_names
from typethon.syntax.new_nodes import called, declaring, loaded
from typethon.syntax.scopes import Scope, global_names, holder, scope_table, scopes_in, within
from typethon.syntax.statements import assigned_call, assigned_name, called_statement, replaced_in, undocumented
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import own_nodes, walk
from typethon.validate.entry_guard import is_main_guard

APP_IN_FUNCTION = (
    "the routes of an app are read when the program is compiled, so the app is a variable at the top level of a file"
)
TOP_ADVICE = help_only(
    "write `app = FastAPI(...)` and the lines that add its routes at the top level, in place of the function that "
    "makes it"
)
ONCE = "write `app = {name}(...)` at the top level, above the guard, and use `app` in every other place"
ROUTE_ADVICE = help_only(
    "write the line beside the one that makes the app, and test the condition inside the route function"
)
SHARED = ("str", "int", "float", "bool", "bytes", "Path")
BLOCKS = (ast.If, ast.For, ast.While, ast.With, ast.Try, ast.TryStar, ast.Match)


@dataclass(frozen=True)
class Use:
    call: ast.Call
    step: ast.stmt
    run: ast.Call | None = None


@dataclass(frozen=True)
class Refused:
    at: ast.AST
    why: str
    fix: Fix


def makes_app(node: ast.AST | None, unit: Unit) -> bool:
    return isinstance(node, ast.Call) and unit.imports.web_name(node.func) == "FastAPI"


def made_apps(tree: ast.Module, unit: Unit) -> list[ast.Call]:
    return [n for n in calls_within(tree) if makes_app(n, unit)]


def misses_app(errors: Diagnostics) -> bool:
    return any(d.message == APP_IN_FUNCTION for d in errors.found)


def makers(tree: ast.Module, unit: Unit) -> list[Function]:
    functions = [f for f in tree.body if isinstance(f, Function)]
    return [f for f in functions if any(makes_app(n, unit) for n in own_nodes(f))]


def served_alone(node: ast.stmt, unit: Unit) -> ast.Call | None:
    if not is_main_guard(node) or does_more(node, unit, ()):
        return None
    steps, _ = served_from(node.body, unit, ())
    return called_statement(steps[0]) if steps else None


def use_of(name: ast.Name, tree: ast.Module, unit: Unit) -> Use | None:
    for step in tree.body:
        made = assigned_call(step)
        if made is not None and made.func is name and assigned_name(step) is not None:
            return Use(made, step)
        run = served_alone(step, unit)
        given = None if run is None else sole_argument(run, alone=False)
        if isinstance(given, ast.Call) and given.func is name:
            return Use(given, step, run)
    return None


def app_name(maker: Function, unit: Unit) -> str | None:
    returns = [n for n in own_nodes(maker) if isinstance(n, ast.Return)]
    last = returns[0].value if returns == maker.body[-1:] else None
    made = {assigned_name(step) for step in maker.body if makes_app(assigned_call(step), unit)}
    return last.id if isinstance(last, ast.Name) and last.id in made else None


def captured(scope: Scope) -> set[str]:
    own = within(scope)
    inner = [part for part in scopes_in(scope) if part not in own]
    return {n.id for part in inner for n in part.reads if holder(part, n.id) is scope}


def called_later(maker: ast.FunctionDef, tree: ast.Module) -> Fix:
    defaults = [d for _, d in [*positional_defaults(maker.args), *keyword_defaults(maker.args)]]
    if None in defaults or "app" in names_beside(tree, maker):
        return help_only(ONCE.format(name=maker.name))
    end = span_of(maker)
    after = Span(end.end_line, end.end_col, end.end_line, end.end_col, end.file)
    line = f"app = {maker.name}()"
    return Fix(f"write `{line}` after the function", Applicability.UNSAFE, (Edit(after, f"\n\n\n{line}"),))


def wrong_use(maker: ast.FunctionDef, tree: ast.Module, unit: Unit) -> Refused | None:
    uses = names_of([tree], maker.name)
    if not uses:
        return Refused(maker, f"nothing calls `{maker.name}`", called_later(maker, tree))
    if len(uses) > 1:
        why = f"`{maker.name}` is used again here, and each call would make an app of its own"
        return Refused(uses[1], why, help_only(ONCE.format(name=maker.name)))
    if use_of(uses[0], tree, unit) is None:
        why = f"`{maker.name}` is used here, where only the running program knows whether and with what it is called"
        return Refused(uses[0], why, help_only(ONCE.format(name=maker.name)))
    return None


def wrong_shape(maker: Function, unit: Unit) -> Refused | None:
    name, inside = maker.name, own_nodes(maker)
    packed = maker.args.vararg or maker.args.kwarg
    if isinstance(maker, ast.AsyncFunctionDef) or maker.decorator_list or packed or has_yield(inside):
        why = f"`{name}` is not a plain `def`, so its lines do not run once from the first to the last"
        advice = "leave out `async`, `yield`, the decorators, `*args` and `**kwargs` of the function that makes the app"
        return Refused(maker, why, help_only(advice))
    if app_name(maker, unit) is None or (maker.returns and unit.imports.web_name(maker.returns) != "FastAPI"):
        why = f"`{name}` does not end with the app that one of its own lines makes"
        advice = "make it with `app = FastAPI(...)`, not under an `if`, write `-> FastAPI` and end with `return app`"
        return Refused(maker.body[-1], why, help_only(f"{advice}, the one `return`"))
    inner = next((n for n in inside if isinstance(n, ast.ClassDef)), None)
    if inner is not None:
        why = f"CPython names the class `{inner.name}` after `{name}`, which holds it"
        return Refused(inner, why, help_only("move the class to the top level of the file"))
    return None


def wrong_names(maker: Function) -> Refused | None:
    name, scope = maker.name, scope_table(maker)
    for local, sites in scope.sites.items():
        if len(sites) > 1:
            why = f"`{local}` is given a value again here, and a route would read only the last one"
            return Refused(sites[1], why, help_only("give each value a name of its own"))
    for n in walk(maker):
        if isinstance(n, ast.Nonlocal) and not scope.sites.keys().isdisjoint(n.names):
            why = f"a function gives a local of `{name}` another value here, while requests that wait may read it"
            return Refused(n, why, help_only("keep the value in a field of an object, and change the field"))
    outer = global_names(walk(maker)) & {*scope.sites, *(n.id for n in scope.rebinds)}
    if outer:
        changed = min(outer)
        why = f"`{name}` gives the module value `{changed}` a value"
        return Refused(maker, why, help_only(f"assign `{changed}` at the top level, where the other values stand"))
    return None


def parameters(maker: Function) -> dict[ast.arg, ast.expr | None]:
    return dict([*positional_defaults(maker.args), *keyword_defaults(maker.args)])


def arguments(maker: Function, call: ast.Call) -> dict[str, ast.expr] | None:
    known = parameters(maker)
    required = [p.arg for p, default in known.items() if default is None]
    taken = Parameters([p.arg for p in known], len(positional_defaults(maker.args)), required)
    found = None if starred(call.args) else bind(call, taken)
    if not isinstance(found, Bound):
        return None
    left = {p.arg: d for p, d in known.items() if d is not None and p.arg not in found.given}
    return found.given | left


def is_shared(annotation: ast.expr) -> bool:
    return all(named(part, SHARED) for part in present_members(annotation))


def wrong_parameter(p: ast.arg, default: ast.expr | None, kept: Collection[str]) -> Refused | None:
    if p.annotation is None:
        return Refused(p, f"`{p.arg}` has no type", help_only(type_advice(p.arg)))
    if mode_of(p.annotation) == INOUT:
        why = f"`{p.arg}` goes back to the caller after the call, while the routes go on with it"
        return Refused(p, why, help_only(f"write `own[...]` in place of `inout[...]`: {SAID[Mode.OWN]}"))
    if p.arg in kept and mode_of(p.annotation) is None and not is_shared(p.annotation):
        fix = Fix(SAID[Mode.OWN], Applicability.SAFE, around(p.annotation, OWN), (("typethon", OWN),))
        return Refused(p, f"the routes keep `{p.arg}`, which the caller only lends", fix)
    if default is not None and not is_literal(default):
        why = f"CPython works out this default of `{p.arg}` where the `def` stands, not where it is called"
        return Refused(default, why, help_only(f"give `{p.arg}` its value in the call"))
    return None


def wrong_arguments(maker: Function, call: ast.Call) -> Refused | None:
    kept = captured(scope_table(maker))
    for p, default in parameters(maker).items():
        found = wrong_parameter(p, default, kept)
        if found is not None:
            return found
    if arguments(maker, call) is None:
        why = f"the arguments of this call do not fit the parameters of `{maker.name}`"
        return Refused(call, why, help_only("write one argument for each parameter, without `*` and `**`"))
    return None


def refusal(maker: Function, tree: ast.Module, unit: Unit) -> Refused | None:
    found = wrong_shape(maker, unit)
    if found is not None or isinstance(maker, ast.AsyncFunctionDef):
        return found
    found = wrong_names(maker) or wrong_use(maker, tree, unit)
    use = use_of(names_of([tree], maker.name)[0], tree, unit) if found is None else None
    return found if use is None else wrong_arguments(maker, use.call)


def refuse_makers(tree: ast.Module, unit: Unit, errors: Diagnostics) -> None:
    held = {call: maker for maker in makers(tree, unit) for call in calls_within(maker)}
    for call in made_apps(tree, unit):
        problem = refusal(held[call], tree, unit) if call in held else None
        notes = () if problem is None else (Note(span_of(problem.at), problem.why),)
        fix = TOP_ADVICE if problem is None else problem.fix
        errors.record(error_in(span_of(call), Code.INVALID_ENTRY_POINT, APP_IN_FUNCTION, notes, fix))


def refuse_block(node: ast.stmt, routers: Collection[str]) -> None:
    if not isinstance(node, BLOCKS) or is_main_guard(node):
        return
    for call in calls_within(node):
        if isinstance(call.func, ast.Attribute) and named(call.func.value, routers):
            message = f"`{source_text(call.func)}` stands inside another statement, and only the running program knows"
            raise error_at(call, Code.UNSUPPORTED_SYNTAX, f"{message} whether that part runs", ROUTE_ADVICE)


def names_beside(tree: ast.Module, maker: Function) -> set[str]:
    others = [node for node in tree.body if node is not maker]
    known = {i.local for i in imports_in(tree)} | {*dir(builtins)}
    return {name for node in others for name in read_names(node)} | definition_names(others) | known


def rename_binding(node: ast.AST, names: dict[str, str]) -> None:
    if isinstance(node, Function | ast.ExceptHandler | ast.MatchAs | ast.MatchStar) and node.name is not None:
        node.name = names[node.name]
    elif isinstance(node, ast.MatchMapping) and node.rest is not None:
        node.rest = names[node.rest]


def kept_apart(maker: Function, names: dict[str, str], taken: set[str], renames: dict[str, str]) -> None:
    scope = scope_table(maker)
    for name in sorted(scope.sites.keys() & taken - names.keys()):
        names[name] = own_name(name, taken)
        renames[names[name]] = name
    for name in names:
        for node in scope.sites[name]:
            rename_binding(node, names)


def lent_names(maker: Function, given: dict[str, ast.expr], kept: Collection[str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for p in parameters(maker):
        value, written = given[p.arg], p.annotation
        if written is None or not isinstance(value, ast.Name) or p.arg in kept:
            continue
        if mode_of(written) is None and not is_shared(written):
            found[p.arg] = value.id
    return found


def checked_call(maker: Function, given: dict[str, ast.expr], lent: Collection[str], at: ast.Call) -> list[ast.stmt]:
    [checked] = source_at(f"def {maker.name}() -> None: pass", maker)
    assert isinstance(checked, ast.FunctionDef)
    checked.args.args = [p for p in parameters(maker) if p.arg in lent]
    call = called(maker.name, [given[p.arg] for p in checked.args.args], at)
    return [checked, placed(ast.Expr(call), at)]


def unfold(maker: Function, tree: ast.Module, unit: Unit, renames: dict[str, str]) -> dict[str, str]:
    use, app = use_of(names_of([tree], maker.name)[0], tree, unit), app_name(maker, unit)
    given = {} if use is None else arguments(maker, use.call)
    assert use is not None and app is not None and given is not None
    lent = lent_names(maker, given, captured(scope_table(maker)))
    names, outer = dict(lent), assigned_name(use.step)
    if outer is not None:
        names[app] = outer
    made = checked_call(maker, given, lent, use.call) if lent else []
    types = {p.arg: p.annotation for p in parameters(maker)}
    kept_apart(maker, names, names_beside(tree, maker), renames)
    for p, value in given.items():
        written = types[p]
        if p not in lent and written is not None:
            made.append(declaring(names.get(p, p), contract_of(written)[1], value, use.call))
    lines = [step for step in undocumented(maker.body)[:-1] if not isinstance(step, ast.Global)]
    made += replaced_in(lines, Replaced({name: ast.Name(new, ast.Load()) for name, new in names.items()}))
    if use.run is not None:
        use.run.args[0] = loaded(names.get(app, app), use.call)
        made.append(use.step)
    at = tree.body.index(use.step)
    tree.body[at : at + 1] = made
    tree.body.remove(maker)
    return {module: p for p, module in lent.items()}


def unfold_makers(tree: ast.Module, renames: dict[str, str]) -> Unfolded:
    unit, found = unit_of(tree), Unfolded()
    for maker in makers(tree, unit):
        if refusal(maker, tree, unit) is None:
            place = span_of(maker)
            found[place.file, place.line] = unfold(maker, tree, unit, renames)
            rank_statements(tree.body)
    return found
