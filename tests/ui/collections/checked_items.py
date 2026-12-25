import json
from typing import Any


def rows(data: dict[str, Any] | list[Any]) -> list[dict[str, Any]]:
    if not isinstance(data, list):
        raise ValueError("expected an array of records")
    return data


def heads() -> dict[str, Any]:
    return {"a": json.loads('"b"')}


def sent(headers: dict[str, str]) -> int:
    return len(headers)


def main() -> None:
    print(rows([{"a": 1}]), sent(heads()))


if __name__ == "__main__":
    main()
