from typing import Any


def of_optional(state: dict[str, Any] | None) -> str:
    x = (state or {}).get("s")
    print(x)
    return ((state or {}).get("s") or {}).get("c") or "none"


def of_item(state: dict[str, Any]) -> str:
    return (state.get("s") or {}).get("c") or "none"


def of_either(state: dict[str, Any], other: dict[str, Any]) -> str:
    y = (state or other)["s"]
    print(y)
    return ((state or other).get("s") or {}).get("c") or "none"


def made() -> dict[str, Any]:
    return {"s": {"c": "z"}}


def main() -> None:
    x = made().get("s")
    assert x is not None
    x["c"] = "y"
    print(x, made().get("t"))
    print(of_optional({"s": {"c": "z"}}), of_optional(None), of_item({}), of_either({"s": {}}, {}))


if __name__ == "__main__":
    main()
