def f() -> None:
    raise ValueError("a") from None


def main() -> None:
    f()


if __name__ == "__main__":
    main()
