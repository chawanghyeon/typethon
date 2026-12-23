import sys


def leave(how: str) -> None:
    if how == "int":
        sys.exit(3)
    if how == "text":
        sys.exit("bye")
    if how == "none":
        sys.exit()
    if how == "class":
        raise SystemExit
    if how == "zero":
        raise SystemExit(0)
    raise SystemExit("raised")


def status(how: str) -> int:
    try:
        leave(how)
    except SystemExit as stop:
        code = stop.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        print("message", code.upper())
        return 1
    return -1


def text_of(stop: SystemExit) -> str:
    return f"{stop.code}"


def main() -> None:
    kinds = ["int", "text", "none", "class", "zero", "other"]
    print([status(how) for how in kinds])
    for how in kinds:
        try:
            leave(how)
        except SystemExit as stop:
            print(stop.code, stop.code == 3, stop.code is None, text_of(stop))


if __name__ == "__main__":
    main()
