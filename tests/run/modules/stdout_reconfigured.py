import os
import sys


def by_line(on: bool) -> None:
    sys.stdout.reconfigure(line_buffering=on)  # type: ignore


def main() -> None:
    print("before")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore
        sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace", line_buffering=True)  # type: ignore
    print("héllo")
    by_line(True)
    print("a line")
    os.write(1, b"written past the buffer\n")
    print("two\nlines")
    os.write(1, b"past it again\n")
    by_line(False)
    sys.stdout.reconfigure(line_buffering=None, newline="\n", write_through=False)  # type: ignore
    print("after")


if __name__ == "__main__":
    main()
