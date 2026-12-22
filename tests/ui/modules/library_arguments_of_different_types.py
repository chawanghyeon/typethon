from itertools import chain


def main() -> None:
    print(list(chain([1], ["a"])))


if __name__ == "__main__":
    main()
