def appended(t: tuple[int, ...]) -> None:
    t.append(3)


def assigned(t: tuple[int, ...]) -> None:
    t[0] = 5


def deleted(t: tuple[int, ...]) -> None:
    del t[1]


def copied(t: tuple[int, ...]) -> tuple[int, ...]:
    return t.copy()


def listed() -> None:
    xs: tuple[int, ...] = [1, 2]
    print(xs)


def unpacked(t: tuple[int, ...]) -> None:
    a, b = t
    print(a, b)


def main() -> None:
    t: tuple[int, ...] = (1, 2)
    appended(t)
    assigned(t)
    deleted(t)
    print(copied(t))
    listed()
    unpacked(t)


if __name__ == "__main__":
    main()
