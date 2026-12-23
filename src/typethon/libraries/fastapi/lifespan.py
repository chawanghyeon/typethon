from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.fastapi.names import V
from typethon.libraries.fastapi.params import cache_key
from typethon.libraries.fastapi.web_model import Dependency, RouteSpec

STATE = "WEB_STATE"
MOUNTED = "the lifespan of a mounted app never runs, so its lifespan dependencies are never started"


def field_of(index: int) -> str:
    return f"{V}dep{index}"


def reading(index: int) -> str:
    return f"{STATE}.l_{field_of(index)}"


def noted(dep: Dependency, found: dict[str, Dependency]) -> None:
    used = dep.override or dep
    for p in used.params:
        if p.depends is not None:
            noted(p.depends, found)
    if dep.lifespan:
        found.setdefault(cache_key(dep), dep)


def route_lifespan(spec: RouteSpec) -> dict[str, Dependency]:
    found: dict[str, Dependency] = {}
    for dep in [*spec.route.dependencies, *(p.depends for p in spec.route.params if p.depends is not None)]:
        noted(dep, found)
    return found


def lifespan_dependencies(specs: list[RouteSpec]) -> list[Dependency]:
    found: dict[str, Dependency] = {}
    for spec in specs:
        used = route_lifespan(spec)
        if used and spec.app != 0:
            raise error_at(spec.route.node, Code.UNSUPPORTED_SYNTAX, MOUNTED, help_only("start it in the served app"))
        for key, dep in used.items():
            found.setdefault(key, dep)
    return list(found.values())
