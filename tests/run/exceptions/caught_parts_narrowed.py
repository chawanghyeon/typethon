import sys


def main() -> None:
    try:
        sys.exit(3)
    except SystemExit as exc:
        code = exc.code
        print(code if isinstance(code, int) else 2)
        if exc.code is not None and exc.code != 3:
            print("x")
        if isinstance(exc.code, int):
            print("int")
    try:
        open("/nowhere/x")
    except OSError as err:
        if err.errno is not None:
            print(err.errno + 1)


if __name__ == "__main__":
    main()
