from enum import Flag, auto


class Perm(Flag):
    R = auto()
    W = auto()
    RW = R | W


def word(p: Perm = Perm.R) -> str:
    match p:
        case Perm.R:
            return "read"
        case Perm.W | Perm.RW:
            return "write"
        case _:
            return "none"


def maybe(p: Perm | None) -> str:
    match p:
        case None:
            return "missing"
        case Perm.RW:
            return "both"
        case _:
            return "other"


def main() -> None:
    print(word(), word(Perm.W), word(Perm.RW), word(Perm(0)))
    print(maybe(None), maybe(Perm.W | Perm.R), maybe(Perm.R))
    width = 12
    print(f"{Perm.R:>10}|{Perm.W}|{Perm.RW!r}|{Perm.W:*^{width}}|{format(Perm.R, '<8')}|")


if __name__ == "__main__":
    main()
