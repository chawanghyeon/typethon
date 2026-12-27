import json
from typing import Any


def same(a: Any, b: Any) -> bool:
    return a == b


def main() -> None:
    text = (
        "[10000000000000000000000, 1e22, 10000000000000000000001, 9007199254740993, 9007199254740992.0, 1, 1.0, true, "
        "-10000000000000000000000, -1e22, 9223372036854775808, 9223372036854775807, 9.223372036854775807e18, -0.0, 0, "
        "1e308, 2.5]"
    )
    values: list[Any] = json.loads(text)
    for a in values:
        print([same(a, b) for b in values])
    whole: Any = json.loads('{"a": [10000000000000000000000]}')
    other: Any = json.loads('{"a": [1e22]}')
    print(same(whole, other), whole != other, values[1] in whole["a"])


if __name__ == "__main__":
    main()
