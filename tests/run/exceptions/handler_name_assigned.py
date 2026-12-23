from collections.abc import Callable


def replaced() -> None:
    try:
        raise ValueError("a")
    except ValueError as e:
        print(e)
        e = ValueError("b")
        print(e)
        raise


def raised_new() -> None:
    try:
        raise ValueError("a")
    except ValueError as e:  # noqa: F841
        e = ValueError("c")
        raise e


def removed() -> None:
    try:
        raise ValueError("d")
    except ValueError as e:
        print(e)
        del e
        raise


def sometimes(n: int) -> None:
    for i in range(n):
        try:
            try:
                raise KeyError(i)
            except KeyError as e:  # noqa: F841
                if i % 2 == 0:
                    e = KeyError(i * 10)
                print("now", e)
                raise
        except KeyError as last:
            print("raised", last)


def last_of(step: Callable[[], None]) -> None:
    try:
        step()
    except ValueError as last:
        print("last", last)


def main() -> None:
    last_of(replaced)
    last_of(raised_new)
    last_of(removed)
    sometimes(3)


if __name__ == "__main__":
    main()
