import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.fastapi.mounts import Mounts
from typethon.libraries.fastapi.params import keywords, text_option
from typethon.libraries.fastapi.routes import Pending, Router, reject_unknown
from typethon.middle.natives import built

FRONTEND_OPTIONS = ("directory", "fallback", "check_dir")
FALLBACKS = ("auto", "index.html", "404.html")
REST = "/{static_path:path}"
HEAD = (
    "async def {name}({params}) -> ttw_Response:\n"
    "    return ttw__frontend_response(request, {directory!r}, {path}, {fallback!r})\n"
)


def specificity(path: str) -> int:
    return len(path.removesuffix(REST))


def is_none_literal(e: ast.expr) -> bool:
    return isinstance(e, ast.Constant) and e.value is None


class Frontends(Mounts):
    frontends: set[str]
    module_state: list[ast.stmt]

    def method_frontend(self, target: Router, call: ast.Call) -> None:
        options = keywords(call)
        reject_unknown(options, FRONTEND_OPTIONS, "`frontend(...)`")
        if len(call.args) != 1 or "directory" not in options:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`frontend` takes the path, then `directory=` by name")
        if target.prefix:
            raise error_at(
                call,
                Code.UNSUPPORTED_SYNTAX,
                "`frontend` of a router with `prefix=` is not supported: "
                "FastAPI serves it at the prefix of `include_router` alone",
                help_only("give the prefix to `include_router(router, prefix=...)`"),
            )
        directory = text_option(options, "directory", self.literals)
        if not directory:
            raise error_at(options["directory"], Code.INVALID_ARGUMENT_TYPE, "`directory` is a text written out")
        path = self.frontend_path(call.args[0])
        fallback = self.frontend_fallback(options.get("fallback"))
        check = self.frontend_check(options.get("check_dir"))
        if check:
            [stmt] = built(f"ttw__frontend_check({directory!r}, {fallback!r})\n", call)
            self.module_state.append(stmt)
        self.needs.add("files")
        self.frontend_routes(target, path, (directory, fallback), call)

    def frontend_path(self, e: ast.expr) -> str:
        path = self.literals.value(e)
        if not isinstance(path, str) or not path.startswith("/"):
            raise error_at(e, Code.INVALID_ARGUMENTS, "the path of a frontend is a text that starts with `/`")
        return path if path == "/" else path.rstrip("/")

    def frontend_fallback(self, e: ast.expr | None) -> str:
        if e is None:
            return "auto"
        if is_none_literal(e):
            return "none"
        value = self.literals.value(e)
        if value not in FALLBACKS:
            raise error_at(e, Code.INVALID_ARGUMENTS, '`fallback` is `"auto"`, `"index.html"`, `"404.html"` or `None`')
        return str(value)

    def frontend_check(self, e: ast.expr | None) -> bool:
        if e is None:
            return True
        value = self.literals.value(e)
        if value != "auto" and not isinstance(value, bool):
            raise error_at(e, Code.INVALID_ARGUMENTS, '`check_dir` is `True`, `False` or `"auto"`')
        return value is not False

    def frontend_routes(self, router: Router, path: str, given: tuple[str, str], at: ast.Call) -> None:
        base = "" if path == "/" else path
        directory, fallback = given
        for params, argument, found in (
            ("static_path: str, request: ttw_Request", "static_path", f"{base}{REST}"),
            ("request: ttw_Request", '""', base),
        ):
            name = f"ttw_frontend_{len(self.mounted)}"
            source = HEAD.format(name=name, params=params, directory=directory, path=argument, fallback=fallback)
            self.frontends.add(name)
            self.served_route(router, source, found, at)

    def low_priority(self, p: Pending) -> int:
        if p.node.name not in self.frontends:
            return 0
        if p.settings.dependencies:
            raise error_at(
                p.at,
                Code.UNSUPPORTED_SYNTAX,
                "`dependencies` of an app or router do not run for a frontend here: "
                "FastAPI runs them only when the method is GET or HEAD",
                help_only("check the dependency in a middleware"),
            )
        return specificity(p.path) + 1
