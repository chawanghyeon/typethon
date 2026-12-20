def label(n: int) -> int:
    print(n)
    return n


def main() -> None:
    print("{1} {0}".format(label(1), label(2)))


if __name__ == "__main__":
    main()
