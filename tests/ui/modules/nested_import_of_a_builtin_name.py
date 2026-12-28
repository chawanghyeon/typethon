def exact(base: int, times: int) -> int:
    return pow(base, times)


def rough(base: float, times: float, loud: bool) -> float:
    if loud:
        print("rough")
        from math import pow
    else:
        from math import pow
    return pow(base, times)


def rooted(value: float, loud: bool) -> float:
    if loud:
        print("rooted")
        from math import sqrt
    else:
        from math import sqrt
    return sqrt(value)


def main() -> None:
    print(exact(2, 3))
    print(rough(2.0, 0.5, True))
    print(rooted(9.0, False))


if __name__ == "__main__":
    main()
