import ast
import http.client
import json
import re
from dataclasses import dataclass, field, replace

from typethon.libraries.fastapi.openapi.flat_models import Asked, refer_models
from typethon.libraries.fastapi.openapi.order import ordered
from typethon.libraries.fastapi.openapi.pages import RedocPage, SwaggerPage, redoc_html, swagger_page
from typethon.libraries.fastapi.web_model import (
    JSON_MARK,
    Dependency,
    ParamKind,
    Route,
    RouteParam,
    SecurityScheme,
    WebApp,
    path_format,
)
from typethon.libraries.json.crossing import Model, ModelField
from typethon.libraries.pydantic.json_schema import (
    REF_PREFIX,
    SERIALIZATION,
    VALIDATION,
    Json,
    SchemaBook,
    annotation_of,
    blank_class,
    is_model_ref,
    jsonable,
    mapping,
)
from typethon.middle.types import NONE, ClassT, OptT, Type, members_of, required_type
from typethon.syntax.annotation_parts import unannotated
from typethon.syntax.walk import copied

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
ROOT_RAW = "\x01"
ROOT_JSON = "\x02"
RUNTIME_QUOTED = re.compile(r'"\\u0003([0-9a-z])"')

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


def is_reference(schema: object) -> bool:
    return isinstance(schema, dict) and "$ref" in schema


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


def filed(p: RouteParam) -> ModelField:
    return replace(p.info, file=True) if p.kind is ParamKind.FILE else p.info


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
        self.book = SchemaBook(
            replace(self.app.named, models=dict(self.app.named.models)), separate=self.app.separate_schemas
        )

    def is_model(self, t: Type) -> bool:
        return isinstance(t, ClassT) and is_model_ref(t) and t.name in self.book.named.models

    def model_param(self, p: RouteParam) -> Model | None:
        t = required_type(p.info.type)
        if p.kind is ParamKind.PATH or not self.is_model(t):
            return None
        assert isinstance(t, ClassT)
        return self.book.named.models[t.name]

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

    def form_models(self, p: RouteParam) -> list[Model]:
        if p.kind is not ParamKind.FORM or p.embed:
            return []
        t = required_type(p.info.type)
        members = members_of(t)
        if not all(self.is_model(m) for m in members):
            return []
        return [self.book.named.models[m.name] for m in members if isinstance(m, ClassT)]

    def same_model(self, p: RouteParam, first: RouteParam) -> bool:
        written = unannotated(annotation_of(p.info.node))
        return bool(self.form_models(p)) and p.info.type == first.info.type and not isinstance(written, ast.BinOp)

    def embeds(self, params: list[RouteParam]) -> bool:
        first = params[0]
        if len({p.name for p in params}) > 1 or first.embed:
            return True
        if self.form_models(first):
            return not all(self.same_model(p, first) for p in params[1:])
        return first.kind in (ParamKind.FORM, ParamKind.FILE) and not self.is_model(first.info.type)

    def absent_form(self, models: list[Model]) -> Json:
        if any(m.extra in ("allow", "forbid") for m in models):
            return {"maxProperties": 0}
        names = sorted({key for m in models for f in m.fields for key in m.accepted_keys(f)})
        return {"not": {"anyOf": [{"required": [n]} for n in names]}} if names else {}

    def form_schema(self, p: RouteParam) -> Json:
        schema = self.book.field_schema(filed(p), VALIDATION, p.name)
        if "$ref" not in schema:
            schema["title"] = p.info.title or p.name.replace("_", " ").title()
        return self.book.without_repeats(schema)

    def several_names(self, model: Model) -> Json | None:
        several = {f.key: keys for f in model.fields if f.required and len(keys := model.accepted_keys(f)) > 1}
        if not several:
            return None
        definition = self.book.defs[(model.name, VALIDATION)]
        single = [f.key for f in model.fields if f.required and f.key not in several]
        choices = [{"anyOf": [{"required": [key]} for key in keys]} for keys in several.values()]
        return {**copied(definition), "required": single, "allOf": choices}

    def accepting(self, schema: Json, models: list[Model]) -> Json:
        inline = self.several_names(models[0]) if len(models) == 1 else None
        if inline is None:
            return schema
        options = schema.get("anyOf")
        if isinstance(options, list):
            return {**schema, "anyOf": [inline if is_reference(option) else option for option in options]}
        return {**inline, **{key: value for key, value in schema.items() if key != "$ref"}}

    def form_conditions(self, p: RouteParam, models: list[Model]) -> list[Json]:
        schema = self.accepting(self.form_schema(p), models)
        schema.pop("default", None)
        if not isinstance(p.info.type, OptT):
            return [schema]
        options = schema.get("anyOf", [])
        assert isinstance(options, list)
        schema["anyOf"] = [c for c in options if not (isinstance(c, dict) and c.get("type") == "null")]
        absent = self.absent_form(models)
        return [{"not": absent}, schema] if p.info.required else [{"anyOf": [absent, schema]}]

    def grouped_body(self, route: Route, params: list[RouteParam]) -> Json:
        name = f"Body_{unique_id(route)}"
        properties: Json = {}
        required: list[str] = []
        conditions: list[Json] = []
        for p in params:
            models = self.form_models(p)
            if models:
                conditions += self.form_conditions(p, models)
                continue
            schema = self.form_schema(p)
            if p.info.key in properties:
                conditions.append({"properties": {p.info.key: schema}})
            else:
                properties[p.info.key] = schema
            if p.info.required and p.info.key not in required:
                required.append(p.info.key)
        built: Json = {"type": "object", "title": name}
        if properties:
            built["properties"] = properties
        if required:
            built["required"] = required
        built["allOf"] = conditions
        self.book.defs[(name, VALIDATION)] = built
        return self.book.refer(name, VALIDATION)

    def groups_form(self, params: list[RouteParam]) -> bool:
        found = [p for p in params if self.form_models(p)]
        return bool(found) and (self.embeds(params) or any(isinstance(p.info.type, OptT) for p in found))

    def embedded_body(self, route: Route, params: list[RouteParam]) -> Json:
        name = f"Body_{unique_id(route)}"
        fields = {p.name: filed(p) for p in params}
        self.book.named.models[name] = Model(name, list(fields.values()), blank_class(name))
        return self.book.refer(name, VALIDATION)

    def request_body(self, route: Route, params: list[RouteParam]) -> Json | None:
        if not params:
            return None
        embedded = self.embeds(params)
        info = params[0].info
        if self.groups_form(params):
            schema, required = self.grouped_body(route, params), any(p.info.required for p in params)
        elif embedded:
            schema, required = self.embedded_body(route, params), any(p.info.required for p in params)
        else:
            schema, required = self.book.field_schema(info, VALIDATION, info.key), info.required
        body: Json = {"required": True} if required else {}
        content: Json = {"schema": schema}
        if not embedded and not self.groups_form(params) and info.openapi_examples:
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
        schema = copied(SSE_ITEM)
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
            entry = {k: copied(v) for k, v in extra.items() if k != "model"}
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
            schema = self.response_schema(route)
            if route.media_type != JSON_MEDIA or route.text_schema:
                schema = {"type": "string"}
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
            deep_update(op, copied(route.openapi_extra))
        return op

    def path_item(self, route: Route) -> dict[str, Json]:
        collected, body_params = collect(route), flat_body(route.params, route_dependencies(route))
        return {method.lower(): self.operation(route, method, collected, body_params) for method in route.methods}

    def callbacks(self, route: Route) -> Json:
        found: Json = {}
        kept = self.validation_used, dict(self.schemes)
        for callback in route.callbacks:
            path = self.path_item(callback) if callback.include_in_schema else {}
            found[callback.name] = {callback.path: path}
        self.validation_used, self.schemes = kept
        return found

    def parameter_fields(self, route: Route) -> list[ModelField]:
        found: list[ModelField] = []
        for p in (p for group in collect(route).fields.values() for p in group):
            model = self.model_param(p)
            found += [p.info] if model is None else model.fields
        return found

    def answer_fields(self, route: Route) -> list[ModelField]:
        models = (response_model(extra.get("model")) for extra in route.responses.values())
        found = [ModelField(route.name, model, route.node) for model in models if model is not None]
        if route.returns is not None and route.returns != NONE:
            found.append(ModelField(route.name, route.returns, response_node(route)))
        if route.stream_item is not None:
            found.append(ModelField(route.name, route.stream_item, route.node))
        return found

    def asked(self, route: Route) -> list[Asked]:
        if not route.include_in_schema:
            return []
        body = flat_body(route.params, route_dependencies(route))
        alone = not body or not (self.embeds(body) or self.groups_form(body))
        found = [field for callback in route.callbacks for field in self.asked(callback)]
        found += [Asked(filed(p), VALIDATION, alone) for p in body]
        found += [Asked(info, SERIALIZATION) for info in self.answer_fields(route)]
        return found + [Asked(info, VALIDATION) for info in self.parameter_fields(route)]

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
        refer_models([a for route in (*self.app.routes, *self.app.webhooks) for a in self.asked(route)], self.book)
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


def docs_page(app: WebApp, root: str = "") -> str:
    redirect = f"{root}{app.oauth2_redirect}" if app.oauth2_redirect else None
    page = SwaggerPage(
        f"{root}{app.openapi_url}", f"{app.title} - Swagger UI", oauth2_redirect=redirect, init_oauth=app.swagger_oauth
    )
    return swagger_page(replace(page, parameters=app.swagger_parameters))


def redoc_page(app: WebApp, root: str = "") -> str:
    return redoc_html(RedocPage(f"{root}{app.openapi_url}", f"{app.title} - ReDoc"))
