import ast
import re
from abc import abstractmethod

from typethon.astutil import placed, source_text
from typethon.codes import Code
from typethon.errors import error_at, help_only
from typethon.natives import built
from typethon.web_model import Mount, WebApp
from typethon.web_params import Literals, Unit, flag, keywords, text_option
from typethon.web_routes import Declared, Router, reject_unknown

STATIC_OPTIONS = ("directory", "html", "check_dir", "follow_symlink")
STATIC_METHODS = '["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE"]'
STATIC_ALIASES = {
    "ttw_Request": "starlette.requests.Request",
    "ttw_Response": "starlette.responses.Response",
}
MOUNT_PATH = re.compile(r"(?:[^{}]|\{[A-Za-z_][A-Za-z0-9_]*(?::(?:str|path|int|float|uuid))?\})*")
MOUNT_DEPTH = 4
MOUNT_PARAMS = 7
NESTING = f"mounts nest at most {MOUNT_DEPTH} deep, and an app is never mounted in itself or in an app it mounts"


class Mounts:
    unit: Unit
    literals: Literals
    routers: dict[str, Router]
    apps: dict[str, WebApp]
    sites: dict[str, ast.Call]
    serving: str | None
    mounted: list[ast.stmt]
    needs: set[str]

    @abstractmethod
    def require_app(self, router: Router, at: ast.AST) -> WebApp: ...

    @abstractmethod
    def known_router(self, e: ast.expr) -> Router | None: ...

    @abstractmethod
    def call_options(self, call: ast.Call) -> dict[str, ast.expr]: ...

    @abstractmethod
    def add_route(self, router: Router, d: Declared) -> None: ...

    def method_mount(self, target: Router, call: ast.Call) -> None:
        owner = self.require_app(target, call)
        names, options = ("path", "app"), keywords(call)
        reject_unknown(options, (*names, "name"), "`mount(...)`")
        found = dict(zip(names, call.args, strict=False))
        if len(call.args) > len(names) or {*found} & {*options} or not {*names} <= {*found, *options}:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`mount` takes the path and the app, then `name=` by name")
        given = found | options
        text_option(options, "name", self.literals)
        path, mounted = self.mount_path(given["path"]), given["app"]
        if isinstance(mounted, ast.Call) and self.unit.imports.web_name(mounted.func) == "StaticFiles":
            self.mount_files(target, path, mounted, call)
        else:
            owner.mounts.append(Mount(path, self.mounted_app(mounted), len(target.pending), call))

    def mount_path(self, e: ast.expr) -> str:
        path = self.literals.value(e)
        if not isinstance(path, str) or (path and not path.startswith("/")) or not MOUNT_PATH.fullmatch(path):
            raise error_at(
                e,
                Code.INVALID_ARGUMENTS,
                "the path of a mount is empty or starts with `/`, and may hold parameters as `{name}` or `{name:int}`",
            )
        names = re.findall(r"\{([^}:]+)", path)
        if len(names) != len({*names}) or "path" in names or len(names) > MOUNT_PARAMS:
            raise error_at(
                e,
                Code.INVALID_ARGUMENTS,
                f"a mount path has at most {MOUNT_PARAMS} parameters, each named once, none `path`",
            )
        return path.rstrip("/")

    def mounted_app(self, e: ast.expr) -> WebApp:
        router = self.known_router(e)
        if router is None or router.app is None:
            raise error_at(
                e,
                Code.UNRESOLVED_REFERENCE,
                f"`{source_text(e)}` is not a `FastAPI` app of this program",
                help_only("`mount` takes an app declared before it"),
            )
        return router.app

    def mount_files(self, router: Router, prefix: str, files: ast.Call, at: ast.Call) -> None:
        options = self.call_options(files)
        reject_unknown(options, STATIC_OPTIONS, "`StaticFiles(...)`")
        directory = text_option(options, "directory", self.literals)
        if directory is None:
            raise error_at(
                files, Code.INVALID_ARGUMENTS, '`StaticFiles` takes `directory` as a text, as `directory="static"`'
            )
        html = flag(options, "html", self.literals, False)
        follow = flag(options, "follow_symlink", self.literals, False)
        flag(options, "check_dir", self.literals, True)
        self.static_route(router, prefix, (directory, html, follow), at)

    def static_route(self, router: Router, prefix: str, given: tuple[str, bool, bool], at: ast.Call) -> None:
        name = f"ttw_static_{len(self.mounted)}"
        directory, html, follow = given
        body = f"return ttw__static_response(request, {directory!r}, static_path, {html}, {follow})"
        head = f"async def {name}(static_path: str, request: ttw_Request) -> ttw_Response:"
        [node] = built(f"{head}\n    {body}\n", at)
        assert isinstance(node, ast.AsyncFunctionDef)
        self.unit.imports.names.update(STATIC_ALIASES)
        self.unit.defs[name] = node
        self.mounted.append(node)
        self.needs.add("files")
        options = {
            "methods": ast.parse(STATIC_METHODS, mode="eval").body,
            "include_in_schema": ast.parse("False", mode="eval").body,
        }
        path = placed(ast.Constant(f"{prefix}/{{static_path:path}}"), at)
        self.add_route(router, Declared(node, path, options, at))

    def root_app(self) -> WebApp:
        assert self.apps
        mounted = {id(m.app) for a in self.apps.values() for m in a.mounts}
        free = [a for a in self.apps.values() if id(a) not in mounted]
        served = self.apps.get(self.serving) if self.serving is not None else None
        named = [a for a in free if a.variable == "app"]
        if served is None:
            served = free[0] if len(free) == 1 else named[0] if named else None
        if served is None and not free:
            raise error_at(next(m.at for a in self.apps.values() for m in a.mounts), Code.INVALID_ARGUMENTS, NESTING)
        if served is None:
            first, other = free[:2]
            raise error_at(
                self.sites[other.variable],
                Code.NAME_CONFLICT,
                f"`{first.variable}` and `{other.variable}` are both served, as neither is mounted in the other",
                help_only(f"mount one with `{first.variable}.mount(path, {other.variable})`"),
            )
        return served

    def walk(self, app: WebApp, above: tuple[WebApp, ...], dynamic: bool, found: list[WebApp]) -> None:
        here = (*above, app)
        if all(app is not seen for seen in found):
            found.append(app)
        for mount in app.mounts:
            inside = dynamic or "{" in mount.path
            if any(mount.app is a for a in here) or len(here) > MOUNT_DEPTH:
                raise error_at(mount.at, Code.INVALID_ARGUMENTS, NESTING)
            if inside and mount.app.root_path_in_servers and "servers" in mount.app.extra:
                raise error_at(
                    mount.at,
                    Code.INVALID_ARGUMENTS,
                    "an app mounted at a path with parameters cannot give `servers`, as its document names that path",
                    help_only("give `root_path_in_servers=False` to the mounted app, or drop `servers`"),
                )
            self.walk(mount.app, here, inside, found)

    def mounted_apps(self) -> list[WebApp]:
        root = self.root_app()
        found: list[WebApp] = []
        self.walk(root, (), False, found)
        for app in self.apps.values():
            if all(app is not seen for seen in found):
                raise error_at(
                    self.sites[app.variable],
                    Code.NAME_CONFLICT,
                    f"`{app.variable}` is not mounted in the served app `{root.variable}`",
                    help_only(f"mount it with `{root.variable}.mount(path, {app.variable})`"),
                )
            if app is not root and app.root_path:
                raise error_at(
                    self.sites[app.variable],
                    Code.UNSUPPORTED_SYNTAX,
                    "a mounted app takes no `root_path`, as the path it is mounted at is its root",
                )
            if app is not root and app.middleware:
                raise error_at(
                    app.middleware[0],
                    Code.UNSUPPORTED_SYNTAX,
                    "middleware of a mounted app is not supported yet",
                    help_only("add it to the served app"),
                )
            if app is not root and (app.lifespan is not None or app.startup or app.shutdown):
                raise error_at(
                    self.sites[app.variable],
                    Code.UNSUPPORTED_SYNTAX,
                    "a mounted app starts no `lifespan` or event handler of its own, as starlette's `Mount` runs none",
                    help_only("give them to the served app"),
                )
        return found
