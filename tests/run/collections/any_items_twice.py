from typing import Any


def shown(d: dict[str, Any]) -> str:
    return ", ".join(f"{k}={v}" for k, v in d.items())


def maybe(d: dict[str, Any] | None = None) -> int:
    return 0 if d is None else len(d)


def main() -> None:
    first = {"a": "1"}
    second = {"b": "2", "c": "3"}
    print(shown(first))
    print(shown(second), maybe(first))
    print(maybe(second), maybe())


if __name__ == "__main__":
    main()
