from enum import Flag, auto


class Perm(Flag):
    R = auto()
    W = auto()


def main() -> None:
    print(Perm.R | 2)


if __name__ == "__main__":
    main()
