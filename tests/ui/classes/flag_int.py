from enum import IntFlag


class Perm(IntFlag):
    R = 4
    W = 2


def main() -> None:
    print(Perm.R | Perm.W)


if __name__ == "__main__":
    main()
