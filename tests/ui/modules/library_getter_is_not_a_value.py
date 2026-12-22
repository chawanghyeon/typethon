from operator import itemgetter


def main() -> None:
    pick = itemgetter(1)
    print(pick([1, 2]))


if __name__ == "__main__":
    main()
