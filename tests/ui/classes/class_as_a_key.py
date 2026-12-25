from types import NoneType

COUNTS: dict[type[ValueError], int] = {}


def plain(value: int | str | None) -> bool:
    return isinstance(value, (int, NoneType))


def main() -> None:
    print(plain(1), len(COUNTS))


if __name__ == "__main__":
    main()
