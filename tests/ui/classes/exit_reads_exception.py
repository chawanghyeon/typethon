from typing import Self


class Logged:
    def __enter__(self) -> Self:
        print("in")
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> bool:
        print(exc_type)
        return exc_type is ValueError


class Traced:
    def __enter__(self) -> None:
        print("in")

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        print(exc, tb)


class Named:
    def __enter__(self) -> None:
        print("in")

    def __exit__(self, exc_type: object, exc: object, tb: object) -> str:
        return "out"


class Later:
    async def __aenter__(self) -> None:
        print("in")

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> bool:
        return exc is not None


class Holder:
    def __init__(self) -> None:
        self.later: Later = Later()

    async def run(self) -> None:
        async with self.later:
            print("body")


def main() -> None:
    with Logged():
        print("body")


if __name__ == "__main__":
    main()
