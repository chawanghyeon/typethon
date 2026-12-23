class Version:
    def __init__(self, major: int, minor: int) -> None:
        self.major: int = major
        self.minor: int = minor

    def __lt__(self, other: "Version") -> bool:
        if self.major != other.major:
            return self.major < other.major
        return self.minor < other.minor

    def __repr__(self) -> str:
        return f"{self.major}.{self.minor}"


def main() -> None:
    a, b = Version(1, 2), Version(1, 10)
    print(a < b, a > b, b > a)
    versions = [b, Version(0, 9), a]
    versions.sort()
    print(versions)
    versions.sort(reverse=True)
    print(versions)


if __name__ == "__main__":
    main()
