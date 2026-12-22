from dataclasses import dataclass


@dataclass
class WithInit:
    x: int

    def __init__(self, x: int) -> None:
        self.x = x

    def __post_init__(self) -> None:
        print(self.x)


@dataclass
class Taking:
    x: int

    def __post_init__(self, scale: int) -> None:
        print(self.x * scale)


class Plain:
    def __init__(self) -> None:
        self.x = 1

    def __post_init__(self) -> None:
        print(self.x)


def main() -> None:
    print(WithInit(1), Taking(1), Plain().x)


if __name__ == "__main__":
    main()
