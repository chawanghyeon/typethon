from collections.abc import Iterator


def numbers() -> Iterator[int]:
    try:
        yield 1
        raise KeyError("gone")
    except KeyError:
        yield 2


def main() -> None:
    try:
        for n in numbers():
            print(n)
            if n == 2:
                raise ValueError("two")
    except ValueError as err:
        print(repr(err.__context__))
    try:
        try:
            raise KeyError("first")
        except KeyError:
            print(list(numbers()))
            raise ValueError("second") from None
    except ValueError as err:
        print(repr(err.__context__))


if __name__ == "__main__":
    main()
