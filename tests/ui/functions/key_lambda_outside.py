def f(xs: list[str]) -> None:
    key = lambda s: len(s)
    print(xs, key)


def main() -> None:
    f(["b", "a"])


if __name__ == "__main__":
    main()
