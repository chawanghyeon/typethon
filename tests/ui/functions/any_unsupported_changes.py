from typing import Any


def changes(data: dict[str, Any], other: Any) -> None:
    data.setdefault("k", 1)
    other.pop("k")
    other.extend([1])
    other.clear()


def main() -> None:
    changes({"a": 1}, {"b": 2})


if __name__ == "__main__":
    main()
