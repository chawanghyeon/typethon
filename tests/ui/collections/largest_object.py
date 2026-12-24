class Version:
    def __init__(self, number: int) -> None:
        self.number: int = number

    def __lt__(self, other: "Version") -> bool:
        return self.number < other.number


def main() -> None:
    versions = [Version(1), Version(3)]
    print(max(versions).number)
    print(max(v.number for v in versions))


if __name__ == "__main__":
    main()
