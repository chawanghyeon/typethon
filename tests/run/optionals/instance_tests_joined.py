from datetime import datetime
from typing import Any


def stamp(t: float | int | datetime | None = None) -> str:
    if t is None:
        return "none"
    if isinstance(t, float) or isinstance(t, int):
        t = datetime.fromtimestamp(float(t))
    return str(t.year)


def shape(value: int | str | list[int]) -> str:
    if isinstance(value, int) or isinstance(value, str):
        return f"one {value}"
    return f"many {sum(value)}"


def kind(value: Any) -> str:  # noqa: ANN401
    if isinstance(value, dict) or isinstance(value, list) or value is None:
        return "table"
    if value == 3 or isinstance(value, (int, float)) or isinstance(value, bool):
        return "number"
    return "text" if isinstance(value, str) or isinstance(value, bool) else "none"


def main() -> None:
    print(stamp(), stamp(1e9), stamp(10**9), stamp(datetime(2024, 1, 2)))
    print(shape(3), shape("x"), shape([1, 2]))
    print(kind({}), kind([1]), kind(None), kind(3), kind(2.5), kind("a"))


if __name__ == "__main__":
    main()
