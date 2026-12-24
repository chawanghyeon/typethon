import os
from pathlib import Path


def from_file(data: str | None, path: str) -> int:
    if data is None:
        with open(path) as fp:
            data = fp.read()
    return len(data)


def after_finally(data: str | None) -> int:
    if data is None:
        try:
            data = "abc"
        finally:
            print("done")
    return len(data)


def after_handler(data: str | None, text: str) -> int:
    count: int | None = None
    try:
        count = int(text)
    except ValueError:
        count = -1
    else:
        data = "read"
    if data is None:
        try:
            data = text * int(text)
        except ValueError:
            data = "none"
        except OverflowError:
            return 0
    return len(data) + count


def after_raise(text: str) -> int:
    held: int | None = None
    try:
        held = int(text)
    except ValueError as e:
        raise KeyError(text) from e
    return held + 1


def main() -> None:
    path = Path("narrowed_after_try.txt")
    path.write_text("four")
    print(from_file(None, str(path)), from_file("a", str(path)))
    path.unlink()
    print(after_finally(None), after_finally("a"))
    print(after_handler(None, "x"), after_handler(None, "2"), after_handler("ab", "y"))
    print(after_raise("4"))
    try:
        print(from_file(None, "missing/file.txt"))
    except OSError as e:
        print(os.path.basename(e.filename or ""), e.strerror or "", e.errno or 0)
    try:
        after_raise("z")
    except KeyError as e:
        print(e)


if __name__ == "__main__":
    main()
