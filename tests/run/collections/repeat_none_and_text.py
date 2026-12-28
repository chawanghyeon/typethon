from dataclasses import dataclass
from typing import Any


@dataclass
class Event:
    name: str


def slots(count: int) -> list[Event | None]:
    state: list[Event | None] = [None] * count
    if count > 1:
        state[1] = Event("start")
    return state


def pattern(search: str) -> list[Any]:
    params: list[Any] = [1]
    params.extend([f"%{search}%"] * 3)
    params.extend(2 * [search, None, 1.5])
    return params


def main() -> None:
    state = slots(3)
    state[2] = Event("end")
    print(state)
    print(slots(0), slots(1))
    rows: list[list[int] | None] = [None] * 2
    rows[0] = [1]
    print(rows)
    print(pattern("tea"))


if __name__ == "__main__":
    main()
