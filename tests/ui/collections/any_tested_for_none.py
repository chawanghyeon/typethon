import json
from typing import Any


def advice(state: dict[str, Any]) -> list[str]:
    ref = state.get("outside") if state.get("outside") is not None else state.get("inside")
    found: list[str] = []
    if ref is not None and ref >= 23.0:
        found.append("cool")
    elif ref is not None and ref <= 10.0:
        found.append("heat")
    return found


def main() -> None:
    for text in ('{"outside": 30.5}', '{"inside": 2.5}', "{}"):
        print(advice(json.loads(text)))


if __name__ == "__main__":
    main()
