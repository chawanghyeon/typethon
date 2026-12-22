import ast
import copy
import http.client
import json
import re
from dataclasses import dataclass, field, replace

from typethon.openapi_order import ordered
from typethon.openapi_schema import (
    REF_PREFIX,
    SERIALIZATION,
    VALIDATION,
    Json,
    SchemaBook,
    is_model_ref,
    jsonable,
    mapping,
)
from typethon.types import NONE, ClassT, OptT, Type
from typethon.web_model import (
    JSON_MARK,
    Dependency,
    Model,
    ModelField,
    ParamKind,
    Route,
    RouteParam,
    SecurityScheme,
    WebApp,
    path_format,
)

METHODS_WITH_BODY = {"GET", "HEAD", "POST", "PUT", "DELETE", "PATCH"}
STATUS_RANGES = {
    "1XX": "Information",
    "2XX": "Success",
    "3XX": "Redirection",
    "4XX": "Client Error",
    "5XX": "Server Error",
    "DEFAULT": "Default Response",
}
GROUPS = {
    ParamKind.PATH: "path",
    ParamKind.QUERY: "query",
    ParamKind.HEADER: "header",
    ParamKind.COOKIE: "cookie",
}
BODY_KINDS = (ParamKind.BODY, ParamKind.FORM, ParamKind.FILE)
JSON_MEDIA = "application/json"
JSONL_MEDIA = "application/jsonl"
SSE_MEDIA = "text/event-stream"
SSE_ITEM: Json = {
    "type": "object",
    "properties": {
        "data": {"type": "string"},
        "event": {"type": "string"},
        "id": {"type": "string"},
        "retry": {"type": "integer", "minimum": 0},
    },
}
FAVICON = "https://fastapi.tiangolo.com/img/favicon.png"
SWAGGER_JS = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"
SWAGGER_CSS = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css"
REDOC_JS = "https://cdn.jsdelivr.net/npm/redoc@2/bundles/redoc.standalone.js"
FONTS = "https://fonts.googleapis.com/css?family=Montserrat:300,400,700|Roboto:300,400,700"
ROOT_RAW = "\x01"
ROOT_JSON = "\x02"
RUNTIME_QUOTED = re.compile(r'"\\u0003([0-9a-z])"')
SWAGGER_PARAMETERS: Json = {
    "dom_id": "#swagger-ui",
    "layout": "BaseLayout",
    "deepLinking": True,
    "showExtensions": True,
    "showCommonExtensions": True,
}
REDIRECT_SCRIPT = """<!doctype html>
<html lang="en-US">
<head>
    <title>Swagger UI: OAuth2 Redirect</title>
</head>
<body>
<script>
    'use strict';
    function run () {
        var oauth2 = window.opener.swaggerUIRedirectOauth2;
        var sentState = oauth2.state;
        var redirectUrl = oauth2.redirectUrl;
        var isValid, qp, arr;

        if (/code|token|error/.test(window.location.hash)) {
            qp = window.location.hash.substring(1).replace('?', '&');
        } else {
            qp = location.search.substring(1);
        }

        arr = qp.split("&");
        arr.forEach(function (v,i,_arr) { _arr[i] = '"' + v.replace('=', '":"') + '"';});
        qp = qp ? JSON.parse('{' + arr.join() + '}',
                function (key, value) {
                    return key === "" ? value : decodeURIComponent(value);
                }
        ) : {};

        isValid = qp.state === sentState;

        if ((
          oauth2.auth.schema.get("flow") === "accessCode" ||
          oauth2.auth.schema.get("flow") === "authorizationCode" ||
          oauth2.auth.schema.get("flow") === "authorization_code"
        ) && !oauth2.auth.code) {
            if (!isValid) {
                oauth2.errCb({
                    authId: oauth2.auth.name,
                    source: "auth",
                    level: "warning",
                    message: "Authorization may be unsafe, passed state was changed in server. The passed state wasn't returned from auth server."
                });
            }

            if (qp.code) {
                delete oauth2.state;
                oauth2.auth.code = qp.code;
                oauth2.callback({auth: oauth2.auth, redirectUrl: redirectUrl});
            } else {
                let oauthErrorMsg;
                if (qp.error) {
                    oauthErrorMsg = "["+qp.error+"]: " +
                        (qp.error_description ? qp.error_description+ ". " : "no accessCode received from the server. ") +
                        (qp.error_uri ? "More info: "+qp.error_uri : "");
                }

                oauth2.errCb({
                    authId: oauth2.auth.name,
                    source: "auth",
                    level: "error",
                    message: oauthErrorMsg || "[Authorization failed]: no accessCode received from the server."
                });
            }
        } else {
            oauth2.callback({auth: oauth2.auth, token: qp, isValid: isValid, redirectUrl: redirectUrl});
        }
        window.close();
    }

    if (document.readyState !== 'loading') {
        run();
    } else {
        document.addEventListener('DOMContentLoaded', function () {
            run();
        });
    }
</script>
</body>
</html>
"""  # noqa: E501

OUTER = ("servers", "tags", "externalDocs")


def unique_id(route: Route) -> str:
    if route.unique_id is not None:
        return route.unique_id
    text = re.sub(r"\W", "_", f"{route.name}{path_format(route.path)}")
    return f"{text}_{route.methods[0].lower()}"


def description_of(route: Route) -> str:
    text = route.description
    if not text and isinstance(route.node, ast.FunctionDef | ast.AsyncFunctionDef):
        text = ast.get_docstring(route.node)
    return (text or "").split("\f")[0].strip()


def body_allowed(status: int) -> bool:
    return status >= 200 and status not in (204, 205, 304)


def status_text(code: object) -> str | None:
    key = str(code).upper()
    if key in STATUS_RANGES:
        return STATUS_RANGES[key]
    return http.client.responses.get(int(key)) if key.isdigit() else None


def deep_update(main: Json, update: Json) -> None:
    for key, value in update.items():
        current = main.get(key)
        if isinstance(current, dict) and isinstance(value, dict):
            deep_update(current, value)
        elif isinstance(current, list) and isinstance(value, list):
            main[key] = current + value
        else:
            main[key] = value


def response_model(model: object) -> Type | None:
    if isinstance(model, str):
        return ClassT(model)
    return model if isinstance(model, Type) else None


def blank_class(name: str) -> ast.ClassDef:
    return ast.ClassDef(name=name, bases=[], keywords=[], body=[], decorator_list=[])


def media_type(params: list[RouteParam]) -> str:
    kinds = {p.kind for p in params}
    if ParamKind.FILE in kinds:
        return "multipart/form-data"
    return "application/x-www-form-urlencoded" if ParamKind.FORM in kinds else JSON_MEDIA


def used_dependencies(params: list[RouteParam]) -> list[Dependency]:
    return [p.depends for p in params if p.kind is ParamKind.DEPENDS and p.depends is not None]


def route_dependencies(route: Route) -> list[Dependency]:
    return [*route.dependencies, *used_dependencies(route.params)]


def flat_body(params: list[RouteParam], dependencies: list[Dependency]) -> list[RouteParam]:
    found = [p for p in params if p.kind in BODY_KINDS]
    for dependency in dependencies:
        found += flat_body(dependency.params, used_dependencies(dependency.params))
    return found


def merged_scopes(parent: list[str], own: tuple[str, ...]) -> list[str]:
    return list(dict.fromkeys([*parent, *own]))


@dataclass
class Collected:
    fields: dict[str, list[RouteParam]] = field(default_factory=lambda: {g: [] for g in GROUPS.values()})
    securities: list[tuple[SecurityScheme, list[str]]] = field(default_factory=list)

    def take(self, params: list[RouteParam]) -> None:
        for p in params:
            if p.kind in GROUPS:
                self.fields[GROUPS[p.kind]].append(p)


def collect(route: Route) -> Collected:
    out = Collected()
    stack: list[tuple[Dependency | None, list[str]]] = [(None, [])]
    seen: list[tuple[str, tuple[str, ...]]] = []
    while stack:
        dependency, parent = stack.pop()
        security = None if dependency is None else dependency.security
        scopes = merged_scopes(parent, security.scopes if security else ())
        key = (route.func if dependency is None else dependency.func, tuple(sorted(scopes)))
        if key in seen:
            continue
        seen.append(key)
        params = route.params if dependency is None else dependency.params
        out.take(params)
        if security is not None and security.scheme is not None:
            out.securities.append((security.scheme, scopes))
        children = route_dependencies(route) if dependency is None else used_dependencies(params)
        stack.extend((child, scopes) for child in reversed(children))
    return out


def security_parts(pairs: list[tuple[SecurityScheme, list[str]]]) -> tuple[list[Json], Json]:
    merged: dict[str, list[str]] = {}
    definitions: Json = {}
    for scheme, scopes in pairs:
        definitions[scheme.name] = scheme.definition
        merged[scheme.name] = list(dict.fromkeys([*merged.get(scheme.name, []), *scopes]))
    return [{name: scopes} for name, scopes in merged.items()], definitions


def merged_parameters(params: list[Json]) -> list[Json]:
    found: dict[tuple[object, object], Json] = {}
    for param in params:
        found[(param["in"], param["name"])] = param
    for param in params:
        if param.get("required"):
            found[(param["in"], param["name"])] = param
    return list(found.values())


def wire_name(alias: str | None, name: str, group: str) -> str:
    if alias:
        return alias
    return name.replace("_", "-") if group == "header" else name


def validation_definitions() -> Json:
    return {
        "ValidationError": {
            "title": "ValidationError",
            "type": "object",
            "properties": {
                "loc": {
                    "title": "Location",
                    "type": "array",
                    "items": {"anyOf": [{"type": "string"}, {"type": "integer"}]},
                },
                "msg": {"title": "Message", "type": "string"},
                "type": {"title": "Error Type", "type": "string"},
                "input": {"title": "Input"},
                "ctx": {"title": "Context", "type": "object"},
            },
            "required": ["loc", "msg", "type"],
        },
        "HTTPValidationError": {
            "title": "HTTPValidationError",
            "type": "object",
            "properties": {
                "detail": {
                    "title": "Detail",
                    "type": "array",
                    "items": {"$ref": REF_PREFIX + "ValidationError"},
                }
            },
        },
    }


def response_node(route: Route) -> ast.AST:
    returns = route.node.returns if isinstance(route.node, ast.FunctionDef | ast.AsyncFunctionDef) else None
    return route.response_model or returns or route.node


@dataclass
class Builder:
    app: WebApp
    paths: dict[str, dict[str, Json]] = field(default_factory=dict)
    schemes: Json = field(default_factory=dict)
    validation_used: bool = False
    book: SchemaBook = field(init=False)

    def __post_init__(self) -> None:
        self.book = SchemaBook(dict(self.app.models), separate=self.app.separate_schemas)

    def is_model(self, t: Type) -> bool:
        return isinstance(t, ClassT) and is_model_ref(t) and t.name in self.book.models

    def model_param(self, p: RouteParam) -> Model | None:
        t = p.info.type.inner if isinstance(p.info.type, OptT) else p.info.type
        if p.kind is ParamKind.PATH or not self.is_model(t):
            return None
        assert isinstance(t, ClassT)
        return self.book.models[t.name]

    def parameter(self, group: str, info: ModelField, name: str, required: bool, titled: str | None = None) -> Json:
        schema = self.book.field_schema(info, VALIDATION, titled or name)
        if info.untyped:
            schema = {key: value for key, value in schema.items() if key not in ("type", "anyOf", "format")}
        param: Json = {"name": name, "in": group, "required": required, "schema": schema}
        if info.description:
            param["description"] = info.description
        if info.openapi_examples:
            param["examples"] = jsonable(info.openapi_examples)
        if info.deprecated:
            param["deprecated"] = True
        return param

    def parameters_of(self, group: str, p: RouteParam) -> list[Json]:
        model = self.model_param(p)
        if model is None:
            name = wire_name(p.info.alias, p.name, group)
            return [self.parameter(group, p.info, name, group == "path" or p.info.required)]
        optional = isinstance(p.info.type, OptT) and not p.info.required
        spelled = group if p.info.convert_underscores else ""
        return [
            self.parameter(group, f, wire_name(f.alias, f.name, spelled), f.required and not optional, f.key)
            for f in model.fields
        ]

    def parameter_list(self, collected: Collected) -> list[Json]:
        found: list[Json] = []
        for group in GROUPS.values():
            for p in collected.fields[group]:
                found += self.parameters_of(group, p) if p.info.include_in_schema else []
        return merged_parameters(found)

    def embeds(self, params: list[RouteParam]) -> bool:
        first = params[0]
        if len({p.name for p in params}) > 1 or first.embed:
            return True
        return first.kind in (ParamKind.FORM, ParamKind.FILE) and not self.is_model(first.info.type)

    def embedded_body(self, route: Route, params: list[RouteParam]) -> Json:
        name = f"Body_{unique_id(route)}"
        fields = {p.name: p.info for p in params}
        self.book.models[name] = Model(name, list(fields.values()), blank_class(name))
        return self.book.refer(name, VALIDATION, False)

    def request_body(self, route: Route, params: list[RouteParam]) -> Json | None:
        if not params:
            return None
        embedded = self.embeds(params)
        info = params[0].info
        if embedded:
            schema, required = self.embedded_body(route, params), any(p.info.required for p in params)
        else:
            schema, required = self.book.field_schema(info, VALIDATION, info.key), info.required
        body: Json = {"required": True} if required else {}
        content: Json = {"schema": schema}
        if not embedded and info.openapi_examples:
            content["examples"] = jsonable(info.openapi_examples)
        body["content"] = {media_type(params): content}
        return body

    def response_schema(self, route: Route) -> Json:
        if route.returns is None or route.returns == NONE:
            return {}
        name = f"Response_{route.operation_id or unique_id(route)}"
        node = response_node(route)
        return self.book.field_schema(ModelField(name, route.returns, node), SERIALIZATION, name)

    def stream_content(self, route: Route) -> Json:
        name = f"StreamItem_{route.operation_id or unique_id(route)}"
        item = None
        if route.stream_item is not None:
            item = self.book.field_schema(ModelField(name, route.stream_item, route.node), SERIALIZATION, name)
        if route.stream == "jsonl":
            return {JSONL_MEDIA: {"itemSchema": {} if item is None else item}}
        schema = copy.deepcopy(SSE_ITEM)
        if item is not None:
            data = {"type": "string", "contentMediaType": JSON_MEDIA, "contentSchema": item}
            schema["required"] = ["data"]
            mapping(schema["properties"])["data"] = data
        return {SSE_MEDIA: {"itemSchema": schema}}

    def merge_schema(self, route: Route, code: object, entry: Json, model: Type) -> None:
        name = f"Response_{code}_{unique_id(route)}"
        schema = self.book.field_schema(ModelField(name, model, route.node), SERIALIZATION, name)
        content = mapping(entry.setdefault("content", {}))
        media = mapping(content.setdefault(route.media_type or JSON_MEDIA, {}))
        deep_update(mapping(media.setdefault("schema", {})), schema)

    def additional(self, route: Route, out: Json) -> None:
        for code, extra in route.responses.items():
            key = "default" if str(code).upper() == "DEFAULT" else str(code).upper()
            entry = {k: copy.deepcopy(v) for k, v in extra.items() if k != "model"}
            target = mapping(out.setdefault(key, {}))
            model = response_model(extra.get("model"))
            if model is not None:
                self.merge_schema(route, code, entry, model)
            text = entry.get("description") or target.get("description") or status_text(code) or "Additional Response"
            deep_update(target, entry)
            target["description"] = text

    def responses(self, route: Route, validates: bool) -> Json:
        success: Json = {"description": route.response_description}
        out: Json = {str(route.status_code): success}
        if body_allowed(route.status_code) and route.stream in ("jsonl", "sse"):
            success["content"] = self.stream_content(route)
        elif body_allowed(route.status_code) and route.media_type is not None:
            schema = self.response_schema(route) if route.media_type == JSON_MEDIA else {"type": "string"}
            success["content"] = {route.media_type: {"schema": schema}}
        self.additional(route, out)
        if validates and not any(status in out for status in ("422", "4XX", "default")):
            ref = {"$ref": REF_PREFIX + "HTTPValidationError"}
            out["422"] = {"description": "Validation Error", "content": {JSON_MEDIA: {"schema": ref}}}
            self.validation_used = True
        return out

    def operation(self, route: Route, method: str, collected: Collected, body_params: list[RouteParam]) -> Json:
        op: Json = {}
        if route.tags:
            op["tags"] = list(route.tags)
        op["summary"] = route.summary or route.name.replace("_", " ").title()
        description = description_of(route)
        if description:
            op["description"] = description
        op["operationId"] = route.operation_id or unique_id(route)
        if route.deprecated:
            op["deprecated"] = True
        security, definitions = security_parts(collected.securities)
        if security:
            op["security"] = security
            self.schemes.update(definitions)
        params = self.parameter_list(collected)
        if params:
            op["parameters"] = params
        body = self.request_body(route, body_params) if method in METHODS_WITH_BODY else None
        if body:
            op["requestBody"] = body
        if route.callbacks:
            op["callbacks"] = self.callbacks(route)
        op["responses"] = self.responses(route, any(collected.fields.values()) or bool(body_params))
        if route.openapi_extra:
            deep_update(op, copy.deepcopy(route.openapi_extra))
        return op

    def path_item(self, route: Route) -> dict[str, Json]:
        collected, body_params = collect(route), flat_body(route.params, route_dependencies(route))
        return {method.lower(): self.operation(route, method, collected, body_params) for method in route.methods}

    def callbacks(self, route: Route) -> Json:
        found: Json = {}
        for callback in route.callbacks:
            path = self.path_item(callback) if callback.include_in_schema else {}
            found[callback.name] = {callback.path: path}
        return found

    def add_route(self, route: Route, into: dict[str, dict[str, Json]] | None = None) -> None:
        item = (self.paths if into is None else into).setdefault(path_format(route.path), {})
        item.update(self.path_item(route))

    def webhook_items(self) -> dict[str, dict[str, Json]]:
        found: dict[str, dict[str, Json]] = {}
        for route in self.app.webhooks:
            if route.include_in_schema:
                self.add_route(route, found)
        return found

    def info(self) -> Json:
        info: Json = {"title": self.app.title, "version": self.app.version}
        if self.app.summary:
            info["summary"] = self.app.summary
        if self.app.description:
            info["description"] = self.app.description
        return info | {k: v for k, v in self.app.extra.items() if k not in OUTER}

    def build(self) -> Json:
        for route in self.app.routes:
            if route.include_in_schema:
                self.add_route(route)
        webhooks = self.webhook_items()
        draft: Json = {"openapi": "3.1.0", "info": self.info(), "paths": self.paths}
        if webhooks:
            draft["webhooks"] = webhooks
        draft |= {k: v for k, v in self.app.extra.items() if k in OUTER}
        document, definitions = self.book.finish(draft)
        if self.validation_used:
            definitions.update(validation_definitions())
        components: Json = {}
        if self.schemes:
            components["securitySchemes"] = self.schemes
        if definitions:
            components["schemas"] = {name: definitions[name] for name in sorted(definitions)}
        if components:
            document["components"] = components
        return mapping(ordered(document, "OpenAPI"))


def openapi_document(app: WebApp) -> dict[str, object]:
    return Builder(app).build()


def served_at(document: dict[str, object], root: str, app: WebApp) -> dict[str, object]:
    if not root or not app.root_path_in_servers:
        return document
    declared = document.get("servers", [])
    listed = declared if isinstance(declared, list) else []
    if root in {item.get("url") for item in listed if isinstance(item, dict)}:
        return document
    return {**document, "servers": [{"url": root}, *listed]}


def openapi_bytes(app: WebApp, root: str = "") -> bytes:
    document = served_at(openapi_document(app), root, app)
    text = json.dumps(document, ensure_ascii=False, allow_nan=False, indent=None, separators=(",", ":"))
    text = RUNTIME_QUOTED.sub(lambda found: JSON_MARK + found.group(1), text)
    return (text.replace('"\\u0001"', ROOT_JSON) if root == ROOT_RAW else text).encode("utf-8")


def html_safe_json(value: object) -> str:
    return json.dumps(value).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def indented(lines: list[str]) -> str:
    return "".join(f"    {line}\n" for line in lines)


@dataclass
class SwaggerPage:
    openapi_url: str
    title: str
    css: str = SWAGGER_CSS
    js: str = SWAGGER_JS
    favicon: str = FAVICON
    oauth2_redirect: str | None = None
    init_oauth: dict[str, object] | None = None
    parameters: dict[str, object] = field(default_factory=dict)


def swagger_page(page: SwaggerPage) -> str:
    head = [
        "<!DOCTYPE html>",
        "<html>",
        "<head>",
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">',
        f'<link type="text/css" rel="stylesheet" href="{page.css}">',
        f'<link rel="shortcut icon" href="{page.favicon}">',
        f"<title>{page.title}</title>",
        "</head>",
        "<body>",
        '<div id="swagger-ui">',
        "</div>",
        f'<script src="{page.js}"></script>',
        "<!-- `SwaggerUIBundle` is now available on the page -->",
        "<script>",
        "const ui = SwaggerUIBundle({",
        f"    url: '{page.openapi_url}',",
    ]
    shown = {**SWAGGER_PARAMETERS, **page.parameters}
    options = "".join(f"{html_safe_json(k)}: {html_safe_json(v)},\n" for k, v in shown.items())
    redirect = f"oauth2RedirectUrl: window.location.origin + '{page.oauth2_redirect}'," if page.oauth2_redirect else ""
    tail = [
        "presets: [",
        "    SwaggerUIBundle.presets.apis,",
        "    SwaggerUIBundle.SwaggerUIStandalonePreset",
        "    ],",
        "})",
    ]
    closing = ["</script>", "</body>", "</html>"]
    middle = "\n    ".join(["", *tail])
    oauth = f"\n        ui.initOAuth({html_safe_json(page.init_oauth)})\n        " if page.init_oauth else ""
    return "\n" + indented(head) + "    " + options + redirect + middle + oauth + "\n" + indented(closing) + "    "


def docs_page(app: WebApp, root: str = "") -> str:
    redirect = f"{root}{app.oauth2_redirect}" if app.oauth2_redirect else None
    page = SwaggerPage(
        f"{root}{app.openapi_url}", f"{app.title} - Swagger UI", oauth2_redirect=redirect, init_oauth=app.swagger_oauth
    )
    return swagger_page(replace(page, parameters=app.swagger_parameters))


@dataclass
class RedocPage:
    openapi_url: str
    title: str
    js: str = REDOC_JS
    favicon: str = FAVICON
    fonts: bool = True


def redoc_html(page: RedocPage) -> str:
    head = [
        "<!DOCTYPE html>",
        "<html>",
        "<head>",
        f"<title>{page.title}</title>",
        "<!-- needed for adaptive design -->",
        '<meta charset="utf-8"/>',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
    ]
    fonts = f'\n    <link href="{FONTS}" rel="stylesheet">\n    ' if page.fonts else ""
    body = [
        f'<link rel="shortcut icon" href="{page.favicon}">',
        "<!--",
        "ReDoc doesn't change outer page styles",
        "-->",
        "<style>",
        "  body {",
        "    margin: 0;",
        "    padding: 0;",
        "  }",
        "</style>",
        "</head>",
        "<body>",
        "<noscript>",
        "    ReDoc requires Javascript to function. Please enable it to browse the documentation.",
        "</noscript>",
        f'<redoc spec-url="{page.openapi_url}"></redoc>',
        f'<script src="{page.js}"> </script>',
        "</body>",
        "</html>",
    ]
    return "\n" + indented(head) + "    " + fonts + "\n" + indented(body) + "    "


def redoc_page(app: WebApp, root: str = "") -> str:
    return redoc_html(RedocPage(f"{root}{app.openapi_url}", f"{app.title} - ReDoc"))


def oauth2_redirect_page() -> str:
    lines = REDIRECT_SCRIPT.splitlines()
    return "\n" + "".join(f"    {line}\n" if line else "\n" for line in lines) + "        "
