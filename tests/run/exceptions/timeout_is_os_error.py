class Late(TimeoutError):
    pass


def kind(n: int) -> str:
    try:
        if n == 0:
            raise TimeoutError("late")
        if n == 1:
            raise Late("later")
        raise ValueError("other")
    except OSError as e:
        return f"os {type(e).__name__} {e} {isinstance(e, TimeoutError)}"
    except Exception as e:
        return f"other {e} {isinstance(e, OSError)}"


def main() -> None:
    print(kind(0), kind(1), kind(2))
    try:
        raise TimeoutError("args")
    except TimeoutError as e:
        print(e.args, repr(e))


if __name__ == "__main__":
    main()
