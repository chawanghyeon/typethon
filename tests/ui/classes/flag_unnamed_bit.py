from enum import Flag


class Perm(Flag):
    R = 1
    BOTH = 6


def main() -> None:
    print(Perm.BOTH)


if __name__ == "__main__":
    main()
