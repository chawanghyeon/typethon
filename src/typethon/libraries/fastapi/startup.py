import ast
import math
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.libraries.fastapi.inline import Expansion, expanded, yield_of, yielded_name
from typethon.libraries.fastapi.lifespan import reading
from typethon.libraries.fastapi.names import V, w
from typethon.libraries.fastapi.program import WebProgram, awaited, dependency_type, keyword_arguments
from typethon.libraries.fastapi.web_model import Dependency
from typethon.middle.natives import built
from typethon.syntax.astutil import (
    placed,
)
from typethon.syntax.walk import copied, walk

STARTED = f"{w('started')}()\nawait asyncio.sleep({V}paused)\n"


def lifespan_function(program: WebProgram, anchor: ast.AST) -> list[ast.stmt]:
    app = program.app
    if app.lifespan is None and not app.startup and not app.shutdown and not program.starting and not program.life:
        return []
    [func] = built(f"async def {V}lifespan() -> None: pass", anchor)
    assert isinstance(func, ast.AsyncFunctionDef)
    if app.lifespan is None:

        def inner() -> list[ast.stmt]:
            return [
                *event_calls(program, app.startup, anchor),
                *paused(anchor),
                *event_calls(program, app.shutdown, anchor),
            ]

        func.body = [*program.starting, *started_dependencies(program, 0, anchor, inner)]
        return [func]
    node = copied(program.unit_function(app.lifespan))
    node.args = ast.arguments([], [], None, [], [], None, [])
    if yield_of(node) is not None:
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, "a lifespan that yields state is not supported yet")

    def wrapped() -> list[ast.stmt]:
        return expanded(node, Expansion(f"{V}life", {}, "", "None"), lambda: paused(anchor))

    func.body = [*program.starting, *started_dependencies(program, 0, anchor, wrapped)]
    return [func]


def dependency_call(dep: Dependency, values: dict[str, str]) -> str:
    return awaited(f"{dep.call or dep.func}({keyword_arguments(dep.params, values)})", dep.is_async)


def started_dependencies(
    program: WebProgram, index: int, anchor: ast.AST, inner: Callable[[], list[ast.stmt]]
) -> list[ast.stmt]:
    if index == len(program.life):
        return inner()
    dep, stored = program.life[index], reading(index)
    values = {p.name: program.life_value(p.depends) for p in dep.params if p.depends is not None}
    returns = dependency_type(dep, program.unit)

    def following() -> list[ast.stmt]:
        return started_dependencies(program, index + 1, anchor, inner)

    if not dep.yields:
        call = dependency_call(dep, values)
        return [*built(call if returns == "None" else f"{stored} = {call}", anchor), *following()]
    node = program.unit_function(dep.func)
    scope, var = f"{V}ld{index}", f"{V}lv{index}"
    held = yielded_name(node, scope) or var

    def later() -> list[ast.stmt]:
        save = [] if returns == "None" else built(f"{stored} = {held}", anchor)
        return [*save, *following()]

    return expanded(node, Expansion(scope, values, var, returns), later)


def paused(at: ast.AST) -> list[ast.stmt]:
    stmts = built(STARTED, at)
    for stmt in stmts:
        for n in walk(stmt):
            if isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Name) and n.args[0].id == "$paused":
                n.args = [placed(ast.Constant(math.nan), n)]
    return stmts


def event_calls(program: WebProgram, names: list[str], at: ast.AST) -> list[ast.stmt]:
    calls = [awaited(f"{n}()", isinstance(program.unit.defs[n], ast.AsyncFunctionDef)) for n in names]
    return built("\n".join(calls), at)
