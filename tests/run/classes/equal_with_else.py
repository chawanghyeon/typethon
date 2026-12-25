class P:  # noqa: PLW1641
    def __init__(self, x: int) -> None:
        self.x: int = x

    def __eq__(self, other: object) -> bool:
        if isinstance(other, P):
            return self.x == other.x
        else:
            return False


class Q:  # noqa: PLW1641
    def __init__(self, x: int) -> None:
        self.x: int = x

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Q):
            same = self.x == other.x
        else:
            same = False
        return same

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)


class R:  # noqa: PLW1641
    def __init__(self, x: int) -> None:
        self.x: int = x

    def __eq__(self, other: object) -> bool:
        return isinstance(other, R) and self.x == other.x

    def __ne__(self, other: object) -> bool:
        return isinstance(other, R) and self.x != other.x


class Tag:  # noqa: PLW1641
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __eq__(self, other: object) -> bool:
        """Case does not matter."""
        result = False
        if isinstance(other, Tag) and self.name:
            result = self.name.lower() == other.name.lower()
        return result

    def __ne__(self, other: object) -> bool:
        return not self == other


def main() -> None:
    print(Tag("A") == Tag("a"), Tag("A") != Tag("a"), Tag("") == Tag(""), [Tag("x")] == [Tag("X")])
    print(P(1) == P(1), P(1) != P(2), Q(1) == Q(1), Q(1) != Q(1), R(1) != R(2), R(1) != R(1))


if __name__ == "__main__":
    main()
