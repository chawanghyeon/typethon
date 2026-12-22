from enum import Flag


class Perm(Flag):
    R = 1
    ALL = -1


def main() -> None:
    print(Perm.R)


if __name__ == "__main__":
    main()
