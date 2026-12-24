import sys


def stop(code: int | str | None) -> str:
    try:
        sys.exit(code)
    except SystemExit as exc:
        if isinstance(exc.code, str):
            return "text " + exc.code
        if exc.code is None:
            return "nothing"
        return f"number {exc.code + 1}"


def chosen(ok: bool, name: str | None) -> str:
    try:
        sys.exit(name or (0 if ok else "failed"))
    except SystemExit as exc:
        return str(exc.code)


def why(path: str) -> str:
    try:
        with open(path) as f:
            return f.read()
    except OSError as err:
        if err.strerror and err.filename is not None:
            text = err.strerror
            return text.lower() + " " + err.filename + err.strerror
        return "?"


def main() -> None:
    print(stop(4), stop("bad"), stop(None))
    print(chosen(True, None), chosen(False, None), chosen(True, "x"))
    print(why("/nowhere/at/all"))


if __name__ == "__main__":
    main()
