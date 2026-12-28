import logging


def read(text: str, verbose: bool) -> int:
    try:
        return int(text)
    except ValueError as err:
        print("cannot read", err)
        if verbose:
            import traceback

            traceback.print_exc()
        return -1


def ratio(e: int, over: int) -> int:
    try:
        return e // over
    except (ZeroDivisionError, OverflowError):
        import traceback as tb; print("failed"); logging.error(tb.format_exc())  # noqa: E702
    return 0


def main() -> None:
    print(read("4", True), read("x", True), ratio(1, 0))


if __name__ == "__main__":
    main()
