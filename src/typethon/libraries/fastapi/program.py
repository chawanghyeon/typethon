import ast
from collections.abc import Collection
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.libraries.fastapi.lifespan import reading
from typethon.libraries.fastapi.names import made
from typethon.libraries.fastapi.params import Function, Unit, cache_key, written_return
from typethon.libraries.fastapi.tasks import Scheduled
from typethon.libraries.fastapi.web_model import Dependency, RouteParam, RouteSpec, UrlRoute, WebApp, WebServer
from typethon.syntax.annotation_parts import subscripts
from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import called_name
from typethon.syntax.contracts import contract_of
from typethon.syntax.walk import copied, walk
from typethon.validate.function_rules import GENERATOR


@dataclass
class WebProgram:
    server: WebServer
    unit: Unit
    body: list[ast.stmt]
    scheduled: Scheduled
    module_state: list[ast.stmt] = field(default_factory=list)
    state_source: str = ""
    starting: list[ast.stmt] = field(default_factory=list)
    request_fields: str = ""
    needs: set[str] = field(default_factory=set)
    urls: dict[str, list[UrlRoute]] = field(default_factory=dict)
    inlined: set[str] = field(default_factory=set)
    life: list[Dependency] = field(default_factory=list)

    @property
    def app(self) -> WebApp:
        return self.server.app

    @property
    def apps(self) -> list[WebApp]:
        return self.server.apps

    def unit_function(self, name: str) -> Function:
        return self.unit.function(name)

    @property
    def specs(self) -> list[RouteSpec]:
        return self.server.specs

    @property
    def route_functions(self) -> set[str]:
        return {route.func for app in self.apps for route in app.routes}

    def without(self, names: Collection[str]) -> list[ast.stmt]:
        return [s for s in self.body if not (isinstance(s, Function) and s.name in names)]

    def with_written_types(self, stmts: list[ast.stmt]) -> list[ast.stmt]:
        for s in (n for stmt in stmts for n in walk(stmt) if isinstance(n, ast.AnnAssign) and n.value is not None):
            calls = [n for n in walk(s) if isinstance(n, ast.Call) and called_name(n) == made("read")]
            index = calls[0].args[1] if calls else None
            held = index.value if isinstance(index, ast.Constant) else None
            node = self.server.reads[held].param.info.node if isinstance(held, int) else None
            if isinstance(node, ast.arg) and node.annotation is not None:
                s.annotation = contract_of(copied(node.annotation))[1]
        return stmts

    def life_value(self, dep: Dependency) -> str:
        keys = [cache_key(d) for d in self.life]
        returns = dependency_type(running(dep), self.unit)
        return "None" if returns == "None" else reading(keys.index(cache_key(dep)))


def keyword_arguments(params: list[RouteParam], values: dict[str, str]) -> str:
    return ", ".join(f"{p.name}={values[p.name]}" for p in params)


def awaited(call: str, is_async: bool) -> str:
    return f"await {call}" if is_async else call


def dependency_type(dep: Dependency, unit: Unit) -> str:
    if dep.returns is not None:
        return dep.returns
    target = unit.defs[dep.func]
    if isinstance(target, ast.ClassDef):
        return target.name
    returns = target.returns
    if returns is None or not dep.yields:
        return written_return(target)
    if not isinstance(returns, ast.Subscript):
        raise error_at(returns, Code.INVALID_RETURN_TYPE, GENERATOR)
    return tree_text(subscripts(returns)[0])


def running(dep: Dependency) -> Dependency:
    return dep.override or dep
