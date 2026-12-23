import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.fastapi.openapi.pages import (
    RedocPage,
    SwaggerPage,
    oauth2_redirect_page,
    redoc_html,
    swagger_page,
)
from typethon.libraries.fastapi.params import Literals
from typethon.libraries.pydantic.fields import WRITTEN_TABLE, text_keyed
from typethon.syntax.arguments import given_arguments

SWAGGER = "get_swagger_ui_html"
REDOC = "get_redoc_html"
REDIRECT = "get_swagger_ui_oauth2_redirect_html"
DOCS_PARAMS = {
    SWAGGER: (
        "openapi_url",
        "title",
        "swagger_js_url",
        "swagger_css_url",
        "swagger_favicon_url",
        "oauth2_redirect_url",
        "init_oauth",
        "swagger_ui_parameters",
    ),
    REDOC: ("openapi_url", "title", "redoc_js_url", "redoc_favicon_url", "with_google_fonts"),
    REDIRECT: (),
}
REQUIRED = ("openapi_url", "title")
KNOWN = "the arguments of `{name}` are written as literals or `app.` options, which typethon reads when it compiles"


class DocsArguments:
    def __init__(self, node: ast.Call, name: str, literals: Literals) -> None:
        self.name = name
        self.literals = literals
        if node.args:
            raise error_at(node, Code.INVALID_ARGUMENTS, f"`{name}` takes its arguments by name")
        self.given = given_arguments(node, DOCS_PARAMS[name], name)
        for key in [k for k in REQUIRED if k in DOCS_PARAMS[name]]:
            if key not in self.given:
                raise error_at(node, Code.INVALID_ARGUMENTS, f"`{name}` is missing argument `{key}`")

    def value(self, key: str, default: object) -> object:
        return default if key not in self.given else self.literals.value(self.given[key])

    def text(self, key: str, default: str | None) -> str | None:
        value = self.value(key, default)
        if value is None or isinstance(value, str):
            return value
        raise error_at(
            self.given[key],
            Code.INVALID_ARGUMENT_TYPE,
            f"`{key}` is a text",
            help_only(KNOWN.format(name=self.name)),
        )

    def shown(self, key: str, default: str) -> str:
        return f"{self.text(key, default)}"

    def table(self, key: str) -> dict[str, object] | None:
        value = self.value(key, None)
        if value is None:
            return None
        return text_keyed(self.given[key], value, WRITTEN_TABLE.format(name=key))

    def flag(self, key: str, default: bool) -> bool:
        value = self.value(key, default)
        if isinstance(value, bool):
            return value
        raise error_at(self.given[key], Code.INVALID_ARGUMENT_TYPE, f"`{key}` is `True` or `False`")


def swagger_html(arguments: DocsArguments) -> str:
    base = SwaggerPage("", "")
    page = SwaggerPage(
        arguments.shown("openapi_url", ""),
        arguments.shown("title", ""),
        css=arguments.shown("swagger_css_url", base.css),
        js=arguments.shown("swagger_js_url", base.js),
        favicon=arguments.shown("swagger_favicon_url", base.favicon),
        oauth2_redirect=arguments.text("oauth2_redirect_url", None) or None,
        init_oauth=arguments.table("init_oauth") or None,
        parameters=arguments.table("swagger_ui_parameters") or {},
    )
    return swagger_page(page)


def redoc_page_html(arguments: DocsArguments) -> str:
    base = RedocPage("", "")
    page = RedocPage(
        arguments.shown("openapi_url", ""),
        arguments.shown("title", ""),
        js=arguments.shown("redoc_js_url", base.js),
        favicon=arguments.shown("redoc_favicon_url", base.favicon),
        fonts=arguments.flag("with_google_fonts", True),
    )
    return redoc_html(page)


def docs_html(node: ast.Call, name: str, literals: Literals) -> str:
    arguments = DocsArguments(node, name, literals)
    if name == SWAGGER:
        return swagger_html(arguments)
    if name == REDOC:
        return redoc_page_html(arguments)
    return oauth2_redirect_page()
