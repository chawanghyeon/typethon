import io
import os
import sys
import traceback


class AppError(Exception):
    pass


def deep(n: int) -> int:
    if n == 0:
        raise AppError("deep")
    return deep(n - 1)


def outer() -> None:
    try:
        deep(2)
    except AppError as e:
        raise ValueError("outer") from e


def main() -> None:
    try:
        outer()
    except ValueError:
        print(len(traceback.format_exc().splitlines()) > 5)
        text = traceback.format_exc()
        shown = [line for line in text.splitlines() if not line.startswith("    ")]
        print([line.split(", ", 1)[-1] for line in shown], os.path.basename(__file__))
        buffer = io.StringIO()
        traceback.print_exc(file=buffer)
        print(len(buffer.getvalue().splitlines()) == len(text.splitlines()))
    try:
        {"a": 1}["k"]
    except KeyError as e:
        print(traceback.format_exception_only(e))
        print(traceback.format_exception(e)[-1])


if __name__ == "__main__":
    main()
