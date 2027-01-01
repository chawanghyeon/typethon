def f(xs: list[int]) -> int:
    match xs:
        case [a, *_]:
            return a


def g(xs: list[int]) -> int:
    match xs:
        case []:
            return 0
        case [a, *rest]:
            return a
        case [a, b, *rest]:
            return b


def main() -> None:
    xs = [[1], [2]]
    match xs:
        case [a, _]:
            xs.append([3])
            print(a)
        case _:
            pass
    print(f([1]), g([]))


if __name__ == "__main__":
    main()
