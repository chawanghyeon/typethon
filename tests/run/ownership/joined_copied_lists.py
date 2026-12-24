import copy


def more(rest: list[list[int]]) -> list[list[int]]:
    return [[1], *copy.deepcopy(rest)] + copy.deepcopy(rest)  # noqa: RUF005


def main() -> None:
    print(more([[2]]))
    print([[1]] + [[2]] + more([[3]]))  # noqa: RUF005


if __name__ == "__main__":
    main()
