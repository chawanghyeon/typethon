class Version:  # noqa: PLW1641
    def __init__(self, parts: tuple[int, ...]) -> None:
        self.parts: tuple[int, ...] = parts

    def __eq__(self, other: "Version") -> bool:  # type: ignore
        return self.parts == other.parts

    def __ne__(self, other: "Version") -> bool:  # type: ignore
        return not self == other

    def __lt__(self, other: "Version") -> bool:
        return self.parts < other.parts


def main() -> None:
    a, b = Version((1, 2)), Version((1, 3))
    print(a == b, a != b, a < b)


if __name__ == "__main__":
    main()
