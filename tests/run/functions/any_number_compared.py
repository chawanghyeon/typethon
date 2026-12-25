import json
from typing import Any


def grade(value: Any) -> str:
    if not isinstance(value, (int, float)):
        return "no number"
    if value < 0:
        return "negative"
    return "high" if 10 <= value < 20.5 else "other"


def beyond(value: Any, limit: int) -> bool:
    return isinstance(value, (int, float)) and value > limit


def whole(value: Any) -> str:
    if isinstance(value, (int, float)):
        if isinstance(value, int):
            return "large" if value > 3 else "small"
        return "part"
    return "none"


def main() -> None:
    values: list[Any] = json.loads('[-1, -0.5, 10, 20.4, 20.5, 3, true, "x", null, 9007199254740993]')
    for value in values:
        print(grade(value), beyond(value, 9007199254740992), whole(value))


if __name__ == "__main__":
    main()
