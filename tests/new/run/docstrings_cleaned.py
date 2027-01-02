"""Counts things.

    Usage: count FILE
"""


class Box:
    """A box.

    It holds one thing.
    """

    def open(self) -> int:
        return 1


def main() -> None:
    lines = (__doc__ or "").split("\n")
    print(len(lines), lines[0], lines[2].strip())
    print((Box.__doc__ or "").split("\n")[0], Box().open())


if __name__ == "__main__":
    main()
