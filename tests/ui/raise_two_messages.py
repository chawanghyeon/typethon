def f() -> None:
    raise ValueError("a", "b")


def main() -> None:
    f()


if __name__ == "__main__":
    main()
