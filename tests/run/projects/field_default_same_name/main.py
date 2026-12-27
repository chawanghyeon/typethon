from conf import Box, Conf, shown

limit = 1
label = "main"


class Size:
    pass


def main() -> None:
    made = Conf()
    print(made.limit, made.label, made.scaled())
    print(limit, label, shown())
    print(Box(Conf(3).size()).grown())


if __name__ == "__main__":
    main()
