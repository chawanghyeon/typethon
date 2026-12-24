class Version:
    """A version."""

    __slots__ = ("major", "minor")
    """What each object holds."""

    LIMIT = 3
    """The largest major number."""

    major: int
    """The first number."""
    minor: int

    def __init__(self, major: int, minor: int) -> None:
        self.major = min(major, self.LIMIT)
        self.minor = minor


def main() -> None:
    v = Version(5, 2)
    print(v.major, v.minor, Version.LIMIT)


if __name__ == "__main__":
    main()
