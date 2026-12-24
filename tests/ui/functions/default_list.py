from typethon import borrow, own


def keep(xs: own[list[int]] = []) -> list[int]:
    return xs


def lent(xs: list[int] = []) -> borrow[list[int]]:
    return xs


def filled(xs: list[int] = [1]) -> int:
    return len(xs)


def main() -> None:
    lent().append(1)
    print(keep(), filled())


if __name__ == "__main__":
    main()
