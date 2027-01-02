import sys


def leave(code: int | str | None) -> None:
    sys.exit(code)


def main() -> None:
    for one in (None, 3, "gone"):
        try:
            leave(one)
        except SystemExit as e:
            print([str(e)], repr(e), e.code, e.args)
    try:
        sys.exit()
    except SystemExit as e:
        print([str(e)], repr(e), e.code)
    try:
        raise SystemExit
    except SystemExit as e:
        print([str(e)], repr(e), e.code)


if __name__ == "__main__":
    main()
