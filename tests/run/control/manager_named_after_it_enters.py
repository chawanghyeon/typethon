import asyncio
from typing import Self


class Step:
    def __init__(self, name: str) -> None:
        self.name: str = name
        print("make", name)

    def __enter__(self) -> Self:
        print("enter", self.name)
        return self

    def __exit__(self, *exc: object) -> None:
        print("exit", self.name)

    def __del__(self) -> None:
        print("del", self.name)


class Door:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> Self:
        if self.name == "shut":
            raise ValueError("no entry")
        return self

    def __exit__(self, *exc: object) -> None:
        print("leave", self.name)


class Turn:
    def __init__(self, name: str) -> None:
        self.name: str = name

    async def __aenter__(self) -> Self:
        if self.name == "late":
            raise ValueError("too late")
        print("enter", self.name)
        return self

    async def __aexit__(self, *exc: object) -> None:
        print("exit", self.name)


async def turns() -> None:
    turn = Turn("first")
    try:
        async with Turn("late") as turn:
            print("body", turn.name)
    except ValueError as e:
        print("caught", e, turn.name)
    async with Turn("second") as turn:
        print("body", turn.name)
    print("after", turn.name)


def main() -> None:
    for name in ("a", "b", "c"):
        with Step(name) as step:
            print("body", step.name)
        print("next")
    door = Door("old")
    try:
        with Door("shut") as door:
            print("body", door.name)
    except ValueError as e:
        print("caught", e, door.name)
    print("after", door.name)
    held = Door("open")
    with held as door:
        print("body", door.name)
    print("after", door.name)
    asyncio.run(turns())
    print("end")


if __name__ == "__main__":
    main()
