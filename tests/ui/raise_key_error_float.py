def f() -> None:
    raise KeyError(1.5)


def main() -> None:
    f()


if __name__ == "__main__":
    main()
