from collections.abc import Iterator


def shown(e: Exception) -> str:
    context = e.__context__
    return "no context" if context is None else repr(context)


def after_break() -> None:
    for _ in range(1):
        try:
            raise ValueError("a")
        except ValueError:
            break
    try:
        raise KeyError("b")
    except KeyError as e:
        print("break", shown(e))


def after_continue() -> None:
    for i in range(3):
        try:
            if i < 2:
                raise ValueError(f"a{i}")
            raise KeyError("b")
        except ValueError as e:
            print("continue", shown(e))
            continue
        except KeyError as e:
            print("last", shown(e))


def fail(text: str) -> None:
    raise RuntimeError(text)


def returned() -> int:
    try:
        try:
            raise ValueError("a")
        except ValueError:
            return 1
    finally:
        fail("in finally")


def saved_in_handler() -> None:
    saved = ValueError("saved")
    try:
        try:
            raise KeyError("k")
        except KeyError:
            raise saved  # noqa: B904
    except ValueError as e:
        print("saved", shown(e))


def raised_again() -> None:
    try:
        try:
            raise ValueError("same")
        except ValueError as e:
            raise e
    except ValueError as e:
        print("again", shown(e))


def waiting() -> Iterator[int]:
    try:
        raise ValueError("in generator")
    except ValueError:
        yield 1
        raise RuntimeError("late")  # noqa: B904


def suspended() -> None:
    it = waiting()
    print(next(it))
    try:
        raise KeyError("caller")
    except KeyError as e:
        print("caller", shown(e))
    try:
        print(next(it))
    except RuntimeError as e:
        print("generator", shown(e))


def main() -> None:
    after_break()
    after_continue()
    try:
        print(returned())
    except RuntimeError as e:
        print("return", shown(e))
    saved_in_handler()
    raised_again()
    suspended()


if __name__ == "__main__":
    main()
