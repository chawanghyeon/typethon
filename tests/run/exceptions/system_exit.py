import sys


def leave(code: int) -> None:
    sys.exit(code)


def missing() -> None:
    raise FileNotFoundError("missing.txt")


def main() -> None:
    try:
        leave(3)
    except Exception:
        print("wrong")
    except SystemExit as e:
        print("exit", e)
    try:
        sys.exit("bye")
    except SystemExit as e:
        print(e)
    try:
        sys.exit()
    except SystemExit as e:
        print("[" + str(e) + "]")
    try:
        raise SystemExit
    except SystemExit:
        print("raised")
    try:
        missing()
    except OSError as e:
        print(e)


if __name__ == "__main__":
    main()
