import ast
from collections.abc import Collection
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Diagnostics, Edit, Fix, error_at, help_only, span_of
from typethon.libraries.fastapi.names import V, w
from typethon.libraries.fastapi.params import Function, Literals, Unit, keywords, unit_of
from typethon.libraries.fastapi.routes import reject_unknown
from typethon.syntax.astutil import write_as
from typethon.syntax.calls import called_name
from typethon.syntax.names import loaded_names
from typethon.syntax.new_nodes import loaded
from typethon.syntax.scopes import bound_names, own_parameters
from typethon.syntax.statements import called_statement, is_docstring
from typethon.syntax.walk import copied, walk
from typethon.validate.entry_guard import is_main_guard, validate_guards

RUN, START = "uvicorn.run", "$serve"
SERVED_ONLY = "`uvicorn.run` starts the server only in a program whose guard leads to it"
GUARD_ADVICE = help_only(
    'call this function in the `if __name__ == "__main__"` guard at the end of the program, or take it out: a program '
    "without a guard serves its app on the `--host` and `--port` that the built server is given"
)
NEVER_SERVED = "the program makes an app, but nothing it runs starts the server, so no route would ever answer"
SERVE_ADVICE = help_only(
    "call `uvicorn.run(app)` in the guard or in a function it calls, or take the guard out, so that the built program "
    "serves the app"
)
IDLE = {"reload": (False,), "factory": (False,), "workers": (None, 1)}
SERVE_OPTIONS = ("host", "port", "log_level", "access_log")
LATE_OPTIONS = ("host", "port")
NO_RELOAD = "a compiled server cannot load a changed file again, so `uvicorn.run` takes no `reload` here"
RELOAD_ADVICE = "take `reload` out, and run `typethon serve FILE --reload` while you write the program"
NO_FACTORY = "`factory=True` has uvicorn import the file again and call the function, which a compiled server cannot"
FACTORY_ADVICE = help_only("write `app = create_app()` with your function at the top level, and `uvicorn.run(app)`")
QUIET_LEVELS = ("critical", "error", "warning")
LEVELS = (*QUIET_LEVELS, "info", "debug", "trace")
CHECKED_PORT = (
    f"def {V}checked_port({V}n: int) -> int:\n"
    f"    if {V}n < 0 or {V}n > 65535:\n"
    '        raise OverflowError("bind(): port must be 0-65535.")\n'
    f"    return {V}n\n"
)
LATE_PORT = f"def {V}late_port() -> int:\n    return {V}checked_port({V}given_port())\n"
SERVE_SOURCE = f"""
def {V}serve(host: str = "127.0.0.1", port: int = 8000, log_level: str = "info", access_log: bool = True) -> None:
    {V}level = log_level.lower()
    if {V}level not in {LEVELS}:
        raise KeyError({V}level)
    {V}status = {w("serve")}(host, {V}checked_port(port), {V}level not in {QUIET_LEVELS}, access_log)
    if {V}status != 0:
        raise SystemExit({V}status)
"""


def starts(call: ast.Call, unit: Unit) -> bool:
    return unit.imports.qualified(call.func) == RUN


def runs_in(tree: ast.Module, unit: Unit) -> dict[ast.Call, set[str]]:
    found = {n: set[str]() for n in walk(tree) if isinstance(n, ast.Call) and starts(n, unit)}
    for function in (n for n in walk(tree) if found and isinstance(n, Function)):
        inside = [n for n in walk(function) if isinstance(n, ast.Call) and n in found]
        for call in inside:
            found[call] |= bound_names(function)
    return found


def served_from(body: list[ast.stmt], unit: Unit, gone: Collection[str]) -> tuple[list[ast.stmt], set[str]]:
    through: set[str] = set()
    while True:
        steps = [s for s in body if not is_docstring(s) and not isinstance(s, ast.Pass)]
        call = called_statement(steps[0]) if len(steps) == 1 else None
        name = called_name(call) if call is not None else None
        called = unit.defs.get(name) if name is not None and name not in {*through, *gone} else None
        if not isinstance(called, ast.FunctionDef):
            return steps, through
        through.add(called.name)
        body = called.body


def does_more(guard: ast.If, unit: Unit, gone: Collection[str]) -> bool:
    steps, through = served_from(guard.body, unit, gone)
    local = {a.arg for name in through for a in own_parameters(unit.function(name).args)}
    calls = [called_statement(step) for step in steps]
    plain = [c for c in calls if c is not None and starts(c, unit) and not loaded_names(c) & local]
    return len(steps) > 1 or len(plain) < len(steps)


def commands(tree: ast.Module) -> bool:
    unit = unit_of(tree)
    return any(does_more(node, unit, ()) for node in tree.body if is_main_guard(node))


def held_guards(tree: ast.Module, unit: Unit, runs: Collection[ast.Call], errors: Diagnostics) -> list[ast.stmt]:
    held: list[ast.stmt] = [n for n in tree.body if runs and is_main_guard(n) and does_more(n, unit, errors.gone)]
    if held:
        with errors.within():
            validate_guards(tree, False, errors)
    return held


def without_reload(call: ast.Call) -> Fix:
    parts = [*map(span_of, (*call.args, *call.keywords))]
    at = len(call.args) + [k.arg for k in call.keywords].index("reload")
    gone, before = parts[at], parts[at - 1]
    if at + 1 < len(parts):
        after = parts[at + 1]
        gone = replace(gone, end_line=after.line, end_col=after.col)
    elif at > 0:
        gone = replace(gone, line=before.end_line, col=before.end_col)
    return Fix(RELOAD_ADVICE, Applicability.UNSAFE, (Edit(gone, ""),))


def serve_options(call: ast.Call) -> dict[str, ast.expr]:
    given = keywords(call)
    options = {k: v for k, v in given.items() if not (isinstance(v, ast.Constant) and v.value in IDLE.get(k, ()))}
    if "reload" in options:
        raise error_at(options["reload"], Code.UNSUPPORTED_SYNTAX, NO_RELOAD, without_reload(call))
    if "factory" in options:
        raise error_at(options["factory"], Code.UNSUPPORTED_SYNTAX, NO_FACTORY, FACTORY_ADVICE)
    reject_unknown(options, SERVE_OPTIONS, "`uvicorn.run(...)`")
    return options


def write_start(call: ast.Call, options: dict[str, ast.expr]) -> None:
    write_as(call, copied(call))
    call.func, call.args = loaded(START, call.func), []
    call.keywords = [k for k in call.keywords if k.arg in options]


def second_app(call: ast.Call, served: str, other: str) -> None:
    if served != other:
        raise error_at(
            call,
            Code.NAME_CONFLICT,
            f"a program serves one app, and `uvicorn.run` is given `{served}` in one place and `{other}` here",
            help_only(f"mount one with `{served}.mount(path, {other})`, or give each a program of its own"),
        )


def known_options(options: dict[str, ast.expr], literals: Literals) -> tuple[dict[str, object], dict[str, ast.expr]]:
    kinds = {"host": str, "port": int, "log_level": str, "access_log": bool}
    late = {k: v for k, v in options.items() if k in LATE_OPTIONS and not literals.known(v)}
    found = {k: literals.value(v) for k, v in options.items() if k not in late}
    for key, value in found.items():
        if type(value) is not kinds[key]:
            raise error_at(options[key], Code.INVALID_ARGUMENT_TYPE, f"`{key}` is a literal {kinds[key].__name__}")
    return found, late


def kept_state(node: ast.stmt, commanded: bool) -> ast.stmt:
    if commanded:
        raise error_at(
            node,
            Code.UNSUPPORTED_SYNTAX,
            "the top level puts no state on the app in a program whose guard does more than start the server",
            help_only("move the line into the `lifespan` of the app"),
        )
    return node
