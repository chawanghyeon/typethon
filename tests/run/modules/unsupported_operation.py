import io
import os
import tempfile
from io import UnsupportedOperation

PATH = "unsupported_operation.txt"


def read_back() -> str:
    with open(PATH, "w") as f:
        f.write("some text")
        try:
            return f.read()
        except ValueError as e:
            return f"ValueError: {e}"
        except OSError as e:
            return f"OSError: {e}"


def written() -> str:
    with open(PATH) as f:
        try:
            f.write("more")
        except OSError as e:
            return f"{type(e).__name__}: {e}, {isinstance(e, ValueError)}"
        return "written"


def moved() -> str:
    with open(PATH) as f:
        f.read(2)
        try:
            f.seek(-1, os.SEEK_CUR)
        except UnsupportedOperation as e:
            return str(e)
        return "moved"


def cut() -> str:
    with open(PATH, "rb") as f:
        try:
            f.truncate(1)
        except io.UnsupportedOperation as e:
            return str(e)
        return "cut"


def temporary() -> str:
    with tempfile.NamedTemporaryFile("wb") as f:
        try:
            f.read()
        except ValueError:
            return "ValueError"
        return "read"


def buffered() -> str:
    try:
        return str(io.StringIO("x").fileno())
    except ValueError as e:
        return str(e)


def own_file(readable: bool) -> str:
    if not readable:
        raise io.UnsupportedOperation("closed to readers")
    return "text"


def main() -> None:
    print(read_back())
    print(written())
    print(moved())
    print(cut())
    print(temporary())
    print(buffered())
    try:
        print(own_file(True))
        print(own_file(False))
    except (KeyError, ValueError) as e:
        print("refused", e)
    os.remove(PATH)


if __name__ == "__main__":
    main()
