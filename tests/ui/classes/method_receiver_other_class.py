from dataclasses import dataclass


@dataclass
class A:
    x: int


@dataclass
class B:
    name: str

    def show(self: A) -> int:
        return self.x


def main() -> None:
    b = B("hello")
    print(b.show())


if __name__ == "__main__":
    main()
