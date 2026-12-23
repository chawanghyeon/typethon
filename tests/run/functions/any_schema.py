import json
from typing import Any

from typethon import inout


def fits(value: Any, kind: str) -> bool:  # noqa: PLR0911
    if kind == "object":
        return isinstance(value, dict)
    if kind == "array":
        return isinstance(value, list)
    if kind == "string":
        return isinstance(value, str)
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return value is None if kind == "null" else True


def check(value: Any, schema: Any, path: str, errors: inout[list[str]]) -> None:
    kind: str = schema.get("type", "any")
    if not fits(value, kind):
        errors.append(f"{path}: expected {kind}, got {type(value).__name__}")
        return
    if isinstance(value, dict):
        check_object(value, schema, path, errors)
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            check(item, schema["items"], f"{path}[{i}]", errors)
    if isinstance(value, str) and "minLength" in schema:
        least: int = schema["minLength"]
        if len(value) < least:
            errors.append(f"{path}: shorter than {least}: {value!r}")


def check_object(value: dict[str, Any], schema: Any, path: str, errors: inout[list[str]]) -> None:
    if "required" in schema:
        required: list[str] = schema["required"]
        for name in required:
            if name not in value:
                errors.append(f"{path}: {name} is missing")
    properties = schema.get("properties")
    if isinstance(properties, dict):
        for field, rule in properties.items():
            if field in value:
                check(value[field], rule, f"{path}.{field}", errors)


SCHEMA = """{"type": "object", "required": ["id", "name"], "properties": {
    "id": {"type": "integer"}, "name": {"type": "string", "minLength": 2}, "score": {"type": "number"},
    "tags": {"type": "array", "items": {"type": "string"}}, "on": {"type": "boolean"},
    "owner": {"type": "object", "required": ["mail"], "properties": {"mail": {"type": "string"}}}}}"""


def main() -> None:
    schema = json.loads(SCHEMA)
    for text in (
        '{"id": 1, "name": "ab", "score": 1, "tags": ["x"], "on": true, "owner": {"mail": "a@b"}}',
        '{"id": true, "name": "a", "score": "1", "tags": ["x", 2, null], "on": 0, "owner": {}}',
        '{"name": null, "tags": {}, "owner": [1]}',
        "[1]",
        "1.0",
    ):
        errors: list[str] = []
        check(json.loads(text), schema, "$", errors)
        print(len(errors), errors)


if __name__ == "__main__":
    main()
