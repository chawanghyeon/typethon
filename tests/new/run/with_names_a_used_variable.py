from typing import Self


class Door:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        print("leave", self.name)


def main() -> None:
    door = Door("old")
    print(door.name)
    with Door("new") as door:
        print("body", door.name)
    print("after", door.name)


if __name__ == "__main__":
    main()
