from dataclasses import dataclass


class Outer:
    @dataclass
    class Inner:
        x: int

    def make(self) -> int:
        return Outer.Inner(1).x


def main() -> None:
    print(Outer().make())


if __name__ == "__main__":
    main()
