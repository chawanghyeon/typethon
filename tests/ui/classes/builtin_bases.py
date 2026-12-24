class Counts(dict[str, int]):
    pass


class Rows(list):
    pass


class Tags(set[str]):
    pass


class Pair(tuple[int, int]):
    pass


class Name(str):
    pass


class Meta(type):
    pass


class Unknown(Missing):
    pass


def main() -> None:
    print(1)


if __name__ == "__main__":
    main()
