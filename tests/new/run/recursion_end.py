def fail(n: int) -> None:
    main_again(n)


def main_again(n: int) -> None:
    fail(n)
    print(n)


def main() -> None:
    fail(1)


if __name__ == "__main__":
    main()
