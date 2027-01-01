from collections.abc import Callable


class Box:
    def __init__(self, name: str) -> None:
        self.name: str = name


def show(text: str, then: Callable[[int], None]) -> None:
    then(3)
    print("shown", text)


def main() -> None:
    box = Box("first" * 4)

    def change(n: int) -> None:
        box.name = "other" * n

    show(box.name, change)
    print(box.name)


if __name__ == "__main__":
    main()
