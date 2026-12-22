import itertools


def main() -> None:
    module = itertools
    print(list(itertools.tee([1])))


if __name__ == "__main__":
    main()
