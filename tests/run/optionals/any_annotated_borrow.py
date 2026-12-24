from typing import Any


def f(patch: dict[str, Any], known: dict[str, Any]) -> bool:
    for key, value in patch.items():
        stored: Any = known[key]
        if isinstance(value, dict) and isinstance(stored, dict):
            inner: dict[str, Any] = value
            fields: dict[str, Any] = stored
            if f(inner, fields):
                return True
    return False


def main() -> None:
    print(f({"a": 1}, {"a": {"k": 1}}))


if __name__ == "__main__":
    main()
