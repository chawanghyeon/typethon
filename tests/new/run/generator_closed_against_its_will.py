from collections.abc import Generator


def bad() -> Generator[int, None, None]:
    try:
        yield 1
    finally:
        print("end")
        yield 2


def worse() -> Generator[int, None, None]:
    try:
        yield 1
    finally:
        raise ValueError("x")


def main() -> None:
    a = worse()
    print(next(a))
    try:
        a.close()
    except ValueError as e:
        print("raised", e)
    b = bad()
    print(next(b))
    try:
        b.close()
    except RuntimeError as e:
        print("ignored", e)


if __name__ == "__main__":
    main()
