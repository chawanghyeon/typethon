from enum import Flag, auto


class Perm(Flag):
    R = auto()
    W = auto()


def main() -> None:
    p = Perm.R | Perm.W
    print(p is Perm.W)


if __name__ == "__main__":
    main()
