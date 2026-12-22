from typing import ClassVar


class Counter:
    count: ClassVar[int] = 0

    @classmethod
    def bump(cls) -> int:
        cls.count += 1
        return cls.count


class Special(Counter):
    pass


def main() -> None:
    print(Counter.bump(), Special.bump())


if __name__ == "__main__":
    main()
