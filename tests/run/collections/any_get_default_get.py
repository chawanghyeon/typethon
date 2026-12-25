import json
from typing import Any


def condense(ch: dict[str, Any]) -> dict[str, Any]:
    return {"name": ch.get("name", ch.get("id"))}


def of(data: Any) -> list[dict[str, Any]]:  # noqa: ANN401
    return [{"name": ch.get("name", ch.get("id"))} for ch in data.get("channels", [])]


def listed(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"name": ch.get("name", ch.get("id")), "id": ch.get("id")} for ch in data.get("channels", [])]


def main() -> None:
    d: dict[str, Any] = json.loads('{"channels": [{"id": 3}, {"name": "x"}]}')
    print(condense({"id": 3}), of(d), listed(d))


if __name__ == "__main__":
    main()
