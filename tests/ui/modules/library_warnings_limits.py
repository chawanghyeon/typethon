import atexit
import warnings
from contextvars import ContextVar

ROWS: ContextVar[list[int]] = ContextVar("rows")


def finish() -> None:
    print("done")


def main() -> None:
    warnings.warn("old", stacklevel=3)
    handler = atexit.register(finish)
    ROWS.set([1])
    print(handler)


if __name__ == "__main__":
    main()
