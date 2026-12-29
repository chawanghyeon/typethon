import ast
import re
from collections.abc import Collection
from pathlib import Path

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, FileTop, Fix, error_at, help_only, replaced
from typethon.diagnostics.load_order import SCRIPT
from typethon.libraries.fastapi.params import Literals, flag, length, text_option
from typethon.libraries.fastapi.web_model import FORM_LIMIT_KEYS, RUNTIME_DIGITS, WebApp, runtime_marker
from typethon.libraries.pydantic.fields import WRITTEN_TABLE, text_keyed
from typethon.syntax.astutil import placed
from typethon.syntax.calls import sole_argument
from typethon.syntax.expressions import dotted_name, is_none, string_literal
from typethon.syntax.imports import imports_in
from typethon.syntax.scopes import bound_within
from typethon.syntax.walk import copied, own_nodes, walk

APP_ADVICE = help_only(
    "write the variable that holds the app, `uvicorn.run(app)`, and import it at the top of the file when another "
    'file defines it; a text such as `"main:app"` names it only while CPython runs'
)
ENVIRONMENT_ADVICE = help_only(
    "this file changes `os.environ` first, and an import at the top would run the file of the app before that: read "
    "the environment in the functions of that file, import its app at the top and write `uvicorn.run(app)`"
)
ENVIRONMENT, CHANGES = ("os.environ", "environ"), ("setdefault", "pop", "update")
SETTERS = ("putenv", "unsetenv", "load_dotenv")
NAMED_APP = re.compile(r"((?:[^\W\d]\w*\.)*[^\W\d]\w*):([^\W\d]\w*)")
FOR_TEXTS = ("factory", "app_dir")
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
    return text_keyed(options[name], value, WRITTEN_TABLE.format(name=name))


def body_limit(options: dict[str, ast.expr], literals: Literals) -> int | None:
    found = length(options, "max_body_size", literals)
    if found is not None and found < 0:
        raise error_at(options["max_body_size"], Code.INVALID_ARGUMENTS, "`max_body_size` is 0 or more, or `None`")
    return found


def form_limits(options: dict[str, ast.expr], literals: Literals) -> dict[str, int]:
    shape = f"`form_limits` is a dict written out with the keys {', '.join(f'`{k}`' for k in FORM_LIMIT_KEYS)}"
    if "form_limits" not in options:
        return {}
    given = literals.value(options["form_limits"])
    if given is None:
        return {}
    found: dict[str, int] = {}
    for key, value in text_keyed(options["form_limits"], given, shape).items():
        if key not in FORM_LIMIT_KEYS or not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise error_at(options["form_limits"], Code.INVALID_ARGUMENTS, f"{shape}, each a whole number of 0 or more")
        found[key] = value
    return found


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


def url_text(e: ast.expr) -> ast.expr:
    if isinstance(e, ast.IfExp):
        return placed(ast.IfExp(e.test, url_text(e.body), url_text(e.orelse)), e)
    absent = placed(ast.Constant(""), e)
    if is_none(e):
        return absent
    return e if isinstance(e, ast.Constant) else placed(ast.BoolOp(ast.Or(), [e, absent]), e)


def runtime_slots(apps: list[WebApp]) -> None:
    given = [(app, key) for app in apps for key in app.runtime]
    if len(given) > len(RUNTIME_DIGITS):
        app, key = given[len(RUNTIME_DIGITS)]
        message = f"the apps of a program read at most {len(RUNTIME_DIGITS)} texts and urls when the program runs"
        raise error_at(app.runtime[key], Code.INVALID_ARGUMENTS, message)
    for slot, (app, key) in enumerate(given):
        app.slots[key] = slot
        setattr(app, key, runtime_marker(slot))


def file_returns(node: ast.FunctionDef | ast.AsyncFunctionDef, response_class: ast.expr) -> None:
    if node.returns is not None and ast.dump(node.returns) == ast.dump(response_class):
        return
    for found in own_nodes(node):
        if isinstance(found, ast.Return) and found.value is not None:
            made = ast.Call(copied(response_class), [found.value], [])
            found.value = placed(made, found.value)
    node.returns = copied(response_class)


def taken_in(text: str) -> set[str]:
    tree = ast.parse(text)
    bound = {name for names in bound_within(tree).values() for name in names}
    return bound | {i.local for i in imports_in(tree)}


def names_file(module: str, top: FileTop) -> bool:
    stem = Path(top.path).stem
    return module == top.module or (top.module == SCRIPT and stem in ("", module.rpartition(".")[2]))


def sets_variable(node: ast.AST) -> bool:
    if isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load):
        return dotted_name(node.value) in ENVIRONMENT
    if not isinstance(node, ast.Call):
        return False
    owner, _, name = (dotted_name(node.func) or "").rpartition(".")
    return name in SETTERS or (owner in ENVIRONMENT and name in CHANGES)


def app_by_name(call: ast.Call, top: FileTop, here: Collection[str] = ()) -> Fix | None:
    first = sole_argument(call, alone=False)
    found = None if first is None else NAMED_APP.fullmatch(string_literal(first) or "")
    if first is None or found is None or any(k.arg in FOR_TEXTS for k in call.keywords):
        return None
    module, name = found.groups()
    beside = names_file(module, top)
    known = name in here if beside else name not in taken_in(top.text) or top.spelling(module, name) is not None
    if known and not beside and any(map(sets_variable, walk(ast.parse(top.text)))):
        return ENVIRONMENT_ADVICE
    needs = () if beside else ((module, name),)
    edit = Fix("give `uvicorn.run` the app itself", Applicability.UNSAFE, (replaced(first, name),), needs)
    return edit if known else None
