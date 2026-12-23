from collections.abc import Mapping

from typethon.middle.web_model import EnumTag

SCHEMA = (
    ("$schema", None),
    ("$vocabulary", None),
    ("$id", None),
    ("$anchor", None),
    ("$dynamicAnchor", None),
    ("$ref", None),
    ("$dynamicRef", None),
    ("$defs", "{Schema}"),
    ("$comment", None),
    ("allOf", "[Schema]"),
    ("anyOf", "[Schema]"),
    ("oneOf", "[Schema]"),
    ("not", "Schema"),
    ("if", "Schema"),
    ("then", "Schema"),
    ("else", "Schema"),
    ("dependentSchemas", "{Schema}"),
    ("prefixItems", "[Schema]"),
    ("items", "Schema"),
    ("contains", "Schema"),
    ("properties", "{Schema}"),
    ("patternProperties", "{Schema}"),
    ("additionalProperties", "Schema"),
    ("propertyNames", "Schema"),
    ("unevaluatedItems", "Schema"),
    ("unevaluatedProperties", "Schema"),
    ("type", None),
    ("enum", None),
    ("const", None),
    ("multipleOf", "float"),
    ("maximum", "float"),
    ("exclusiveMaximum", "float"),
    ("minimum", "float"),
    ("exclusiveMinimum", "float"),
    ("maxLength", None),
    ("minLength", None),
    ("pattern", None),
    ("maxItems", None),
    ("minItems", None),
    ("uniqueItems", None),
    ("maxContains", None),
    ("minContains", None),
    ("maxProperties", None),
    ("minProperties", None),
    ("required", None),
    ("dependentRequired", None),
    ("format", None),
    ("contentEncoding", None),
    ("contentMediaType", None),
    ("contentSchema", "Schema"),
    ("title", None),
    ("description", None),
    ("default", None),
    ("deprecated", None),
    ("readOnly", None),
    ("writeOnly", None),
    ("examples", None),
    ("discriminator", "Discriminator"),
    ("xml", None),
    ("externalDocs", "ExternalDocs"),
    ("example", None),
)

PARAMETER_BASE = (
    ("description", None),
    ("required", None),
    ("deprecated", None),
    ("style", None),
    ("explode", None),
    ("allowReserved", None),
    ("schema", "Schema"),
    ("example", None),
    ("examples", "{Example}"),
    ("content", "{MediaType}"),
)

MODELS: Mapping[str, tuple[tuple[str, str | None], ...]] = {
    "OpenAPI": (
        ("openapi", None),
        ("info", "Info"),
        ("jsonSchemaDialect", None),
        ("servers", "[Server]"),
        ("paths", "{PathItem}"),
        ("webhooks", "{PathItem}"),
        ("components", "Components"),
        ("security", None),
        ("tags", "[Tag]"),
        ("externalDocs", "ExternalDocs"),
    ),
    "Info": (
        ("title", None),
        ("summary", None),
        ("description", None),
        ("termsOfService", None),
        ("contact", None),
        ("license", None),
        ("version", None),
    ),
    "Server": (("url", None), ("description", None), ("variables", None)),
    "ExternalDocs": (("description", None), ("url", None)),
    "Discriminator": (("propertyName", None), ("mapping", None)),
    "Tag": (("name", None), ("description", None), ("externalDocs", "ExternalDocs")),
    "Components": (
        ("schemas", "{Schema}"),
        ("responses", "{Response}"),
        ("parameters", "{Parameter}"),
        ("examples", None),
        ("requestBodies", "{RequestBody}"),
        ("headers", "{Header}"),
        ("securitySchemes", "{Security}"),
        ("links", None),
        ("callbacks", None),
        ("pathItems", "{PathItem}"),
    ),
    "PathItem": (
        ("$ref", None),
        ("summary", None),
        ("description", None),
        ("get", "Operation"),
        ("put", "Operation"),
        ("post", "Operation"),
        ("delete", "Operation"),
        ("options", "Operation"),
        ("head", "Operation"),
        ("patch", "Operation"),
        ("trace", "Operation"),
        ("servers", "[Server]"),
        ("parameters", "[Parameter]"),
    ),
    "Operation": (
        ("tags", None),
        ("summary", None),
        ("description", None),
        ("externalDocs", "ExternalDocs"),
        ("operationId", None),
        ("parameters", "[Parameter]"),
        ("requestBody", "RequestBody"),
        ("responses", "{Response}"),
        ("callbacks", "{{PathItem}}"),
        ("deprecated", None),
        ("security", None),
        ("servers", "[Server]"),
    ),
    "Parameter": (*PARAMETER_BASE, ("name", None), ("in", None)),
    "Header": PARAMETER_BASE,
    "RequestBody": (("description", None), ("content", "{MediaType}"), ("required", None)),
    "MediaType": (("schema", "Schema"), ("example", None), ("examples", "{Example}"), ("encoding", None)),
    "Example": (("summary", None), ("description", None), ("value", None), ("externalValue", None)),
    "Response": (("description", None), ("headers", "{Header}"), ("content", "{MediaType}"), ("links", None)),
    "Security": (
        ("type", None),
        ("description", None),
        ("in", None),
        ("name", None),
        ("scheme", None),
        ("bearerFormat", None),
        ("flows", "Flows"),
        ("openIdConnectUrl", None),
    ),
    "Flows": (
        ("implicit", "Flow"),
        ("password", "Flow"),
        ("clientCredentials", "Flow"),
        ("authorizationCode", "Flow"),
    ),
    "Flow": (("refreshUrl", None), ("scopes", None), ("authorizationUrl", None), ("tokenUrl", None)),
    "Schema": SCHEMA,
}


def without_none(value: object) -> object:
    if isinstance(value, dict):
        return {k: without_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [without_none(v) for v in value]
    return value


def widened(value: object) -> object:
    return float(value) if isinstance(value, int) and not isinstance(value, bool) else value


def in_model_order(value: Mapping[str, object], model: str) -> dict[str, object]:
    out: dict[str, object] = {}
    for key, shape in MODELS[model]:
        if value.get(key) is not None:
            out[key] = ordered(value[key], shape)
    for key, extra in value.items():
        if key not in out and extra is not None:
            out[key] = without_none(extra)
    return out


def callback_operations(op: Mapping[str, object]) -> list[object]:
    callbacks = op.get("callbacks")
    if not isinstance(callbacks, dict):
        return []
    paths = [path for item in callbacks.values() if isinstance(item, dict) for path in item.values()]
    return [o for path in paths if isinstance(path, dict) for o in path.values()]


def is_raw(op: object) -> bool:
    if not isinstance(op, dict):
        return False
    tags = op.get("tags")
    if "parameters" in op or (isinstance(tags, list) and any(isinstance(t, EnumTag) for t in tags)):
        return True
    return any(is_raw(inner) for inner in callback_operations(op))


def keeps_order(value: Mapping[str, object], shape: str) -> bool:
    return shape == "PathItem" and any(is_raw(op) for op in value.values())


def ordered(value: object, shape: str | None) -> object:
    if shape is None:
        return without_none(value)
    if shape == "float":
        return widened(value)
    if shape.startswith("[") and isinstance(value, list):
        return [ordered(item, shape[1:-1]) for item in value]
    if shape.startswith("{") and isinstance(value, dict):
        return {key: ordered(item, shape[1:-1]) for key, item in value.items()}
    if isinstance(value, dict) and shape in MODELS and not keeps_order(value, shape):
        return in_model_order(value, shape)
    return without_none(value)
