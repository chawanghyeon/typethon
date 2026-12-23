from collections.abc import Callable, Mapping

from typethon.libraries.fastapi.openapi.links import normal_email, normal_url
from typethon.libraries.fastapi.web_model import EnumTag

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
    ("xml", "XML"),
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
        ("paths", "{PathItem?}"),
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
        ("contact", "Contact"),
        ("license", "License"),
        ("version", None),
    ),
    "Contact": (("name", None), ("url", "url"), ("email", "email")),
    "License": (("name", None), ("identifier", None), ("url", "url")),
    "ServerVariable": (("enum", None), ("default", None), ("description", None)),
    "Server": (("url", None), ("description", None), ("variables", "{ServerVariable}")),
    "XML": (("name", None), ("namespace", None), ("prefix", None), ("attribute", None), ("wrapped", None)),
    "ExternalDocs": (("description", None), ("url", "url")),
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
        ("tags", "[tag]"),
        ("summary", None),
        ("description", None),
        ("externalDocs", "ExternalDocs"),
        ("operationId", None),
        ("parameters", "[Parameter]"),
        ("requestBody", "RequestBody"),
        ("responses", "{Response?}"),
        ("callbacks", "{{PathItem}}"),
        ("deprecated", None),
        ("security", None),
        ("servers", "[Server]"),
    ),
    "Parameter": (*PARAMETER_BASE, ("name", None), ("in", "in")),
    "Header": PARAMETER_BASE,
    "RequestBody": (("description", None), ("content", "{MediaType}"), ("required", None)),
    "MediaType": (("schema", "Schema"), ("example", None), ("examples", "{Example}"), ("encoding", "{Encoding}")),
    "Encoding": (
        ("contentType", None),
        ("headers", "{Header}"),
        ("style", None),
        ("explode", None),
        ("allowReserved", None),
    ),
    "Link": (
        ("operationRef", None),
        ("operationId", None),
        ("parameters", None),
        ("requestBody", None),
        ("description", None),
        ("server", "Server"),
    ),
    "Example": (("summary", None), ("description", None), ("value", None), ("externalValue", "url")),
    "Response": (("description", None), ("headers", "{Header}"), ("content", "{MediaType}"), ("links", "{Link}")),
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


LEAVES: Mapping[str, Callable[[object], object]] = {"float": widened, "url": normal_url, "email": normal_email}


def in_model_order(value: Mapping[str, object], model: str) -> dict[str, object]:
    out: dict[str, object] = {}
    for key, shape in MODELS[model]:
        if value.get(key) is not None:
            out[key] = ordered(value[key], shape)
    for key, extra in value.items():
        if key not in out and extra is not None:
            out[key] = without_none(extra)
    return out


def converts_text(value: object, shape: str | None) -> bool:
    if shape is None:
        return False
    if shape == "tag":
        return isinstance(value, EnumTag)
    if shape in ("in", "url"):
        return isinstance(value, str)
    if isinstance(value, list):
        return shape.startswith("[") and any(converts_text(item, shape[1:-1]) for item in value)
    if not isinstance(value, dict):
        return False
    shapes = dict.fromkeys(value, shape[1:-1]) if shape.startswith("{") else dict(MODELS.get(shape, ()))
    return any(converts_text(item, shapes.get(key)) for key, item in value.items())


def ordered(value: object, shape: str | None) -> object:
    if shape is not None and shape.endswith("?"):
        shape = None if converts_text(value, shape[:-1]) else shape[:-1]
    if shape is None:
        return without_none(value)
    if shape in LEAVES:
        return LEAVES[shape](value)
    if shape.startswith("[") and isinstance(value, list):
        return [ordered(item, shape[1:-1]) for item in value]
    if shape.startswith("{") and isinstance(value, dict):
        return {key: ordered(item, shape[1:-1]) for key, item in value.items()}
    if isinstance(value, dict) and shape in MODELS:
        return in_model_order(value, shape)
    return without_none(value)
