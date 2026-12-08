def broken(n: int) -> list[int]:
    e = [n]
    print("before", e)
    for i in range(3):
        try:
            raise ValueError("x")
        except ValueError as e:
            print("caught", i, e)
            if i == 1:
                break
    e = [n, n]
    return e


def skipped(n: int) -> list[int]:
    out: list[int] = []
    for i in range(n):
        e = [i]
        out = out + e
        try:
            if i % 2 == 0:
                raise ValueError("even")
        except ValueError as e:
            print("skip", e)
            continue
        out = out + e
    return out


def returned(n: int) -> list[int]:
    e = [n]
    print("before", e)
    try:
        raise KeyError(n)
    except KeyError as e:
        print("return", e)
        return [n, n, n]
    return e


def raised(n: int) -> list[int]:
    e = [n]
    print("before", e)
    try:
        try:
            raise ValueError("inner")
        except ValueError as e:
            print("raise", e)
            raise KeyError("outer")  # noqa: B904
    except KeyError:
        e = [n + 1]
    return e


def main() -> None:
    print(broken(4))
    print(skipped(5))
    print(returned(6))
    print(raised(7))


if __name__ == "__main__":
    main()
