import asyncio


class Step:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> None:
        print("enter", self.name)

    def __exit__(self, kind: object, error: object, trace: object) -> None:
        print("exit", self.name, kind is None)

    def __del__(self) -> None:
        print("del", self.name)


class Turn:
    def __init__(self, name: str) -> None:
        self.name: str = name

    async def __aenter__(self) -> None:
        print("enter", self.name)

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        print("exit", self.name, kind is None)

    def __del__(self) -> None:
        print("del", self.name)


def early(n: int) -> int:
    with Step("early"):
        if n > 0:
            return n
    print("fell through")
    return 0


def failing() -> None:
    with Step("failing"):
        raise ValueError("boom")


async def wait() -> None:
    async with Turn("async"):
        print("inside")
    print("after async")


def main() -> None:
    for i in range(3):
        with Step(f"loop {i}"):
            if i == 1:
                continue
            print("body", i)
        print("next")
    with Step("outer"), Step("inner"):
        print("both")
    print("after both")
    print(early(1))
    print(early(0))
    try:
        failing()
    except ValueError as e:
        print("caught", e)
    asyncio.run(wait())
    print("end")


if __name__ == "__main__":
    main()
