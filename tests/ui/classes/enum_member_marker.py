from enum import Enum, member


class Op(Enum):
    ADD = 1

    @member
    def twice(x: int) -> int:
        return x * 2


def main() -> None:
    print(Op.ADD)


if __name__ == "__main__":
    main()
