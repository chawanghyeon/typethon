class Version:
    def __init__(self, major: int, minor: int) -> None:
        self.major: int = major
        self.minor: int = minor

    def __replace__(self, *, major: int | None = None, minor: int | None = None) -> "Version":
        return Version(self.major if major is None else major, self.minor if minor is None else minor)


def main() -> None:
    v = Version(1, 2)
    w = v.__replace__(minor=5)
    print(v.minor, w.major, w.minor, w.__class__.__name__)


if __name__ == "__main__":
    main()
