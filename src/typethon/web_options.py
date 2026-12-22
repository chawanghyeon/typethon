import ast
import copy

from typethon.astutil import own_nodes, placed
from typethon.codes import Code
from typethon.errors import error_at, help_only
from typethon.model_fields import text_keyed
from typethon.web_model import WebApp
from typethon.web_params import Literals, flag, text_option

ROUTE_HANDLER_FIX = 'write what `get_route_handler` wraps around the handler as `@app.middleware("http")`'
DOCS_OPTIONS = (
    "swagger_ui_parameters",
    "swagger_ui_init_oauth",
    "swagger_ui_oauth2_redirect_url",
    "separate_input_output_schemas",
)
REFUSED = {
    "telemetry": (
        "OpenTelemetry spans and metrics need the `opentelemetry` packages, which typethon does not have",
        "leave `telemetry=` out",
    ),
    "max_body_size": (
        "typethon reads a whole body before it checks its size, so it cannot answer 413 as FastAPI does",
        "check `len(await request.body())` in the route",
    ),
    "form_limits": (
        "typethon reads forms with fixed limits of 1000 fields and 1 MB for a text field",
        "leave `form_limits=` out to keep these limits",
    ),
    "route_class": (
        "a route class builds the handler of each route when the program runs, and typethon works the routes out "
        "when it compiles",
        ROUTE_HANDLER_FIX,
    ),
}


def refuse_options(options: dict[str, ast.expr], what: str) -> None:
    for name, value in options.items():
        if name in REFUSED:
            reason, fix = REFUSED[name]
            raise error_at(
                value, Code.UNSUPPORTED_SYNTAX, f"`{name}=...` is not supported in {what}: {reason}", help_only(fix)
            )


def text_dict(options: dict[str, ast.expr], name: str, literals: Literals) -> dict[str, object] | None:
    if name not in options:
        return None
    value = literals.value(options[name])
    if value is None:
        return None
    return text_keyed(options[name], value, f"`{name}` is a dict with text keys, written out")


def docs_options(app: WebApp, options: dict[str, ast.expr], literals: Literals) -> None:
    app.swagger_parameters = text_dict(options, "swagger_ui_parameters", literals) or {}
    app.swagger_oauth = text_dict(options, "swagger_ui_init_oauth", literals)
    app.separate_schemas = flag(options, "separate_input_output_schemas", literals, True)
    if "swagger_ui_oauth2_redirect_url" not in options:
        return
    url = text_option(options, "swagger_ui_oauth2_redirect_url", literals)
    if url and not url.startswith("/"):
        raise error_at(
            options["swagger_ui_oauth2_redirect_url"], Code.INVALID_ARGUMENTS, "the redirect url starts with `/`"
        )
    app.oauth2_redirect = url or None


def file_returns(node: ast.FunctionDef | ast.AsyncFunctionDef, response_class: ast.expr) -> None:
    if node.returns is not None and ast.dump(node.returns) == ast.dump(response_class):
        return
    for found in own_nodes(node):
        if isinstance(found, ast.Return) and found.value is not None:
            made = ast.Call(copy.deepcopy(response_class), [found.value], [])
            found.value = placed(made, found.value)
    node.returns = copy.deepcopy(response_class)
