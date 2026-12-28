class Wildcard:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Wildcard):
            return self.n == other.n
        return True


class Plain:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __eq__(self, other: object) -> bool:
        if self is other:
            return True
        if isinstance(other, Plain):
            same = self.n == other.n
        else:
            same = False
        return same


def wildcard(n: int) -> Wildcard:
    return Wildcard(n)


def plain(n: int) -> Plain:
    return Plain(n)
