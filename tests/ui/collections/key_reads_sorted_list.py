def f(xs: list[str]) -> None:
    xs.sort(key=lambda s: len(xs))
    print(xs)


def main() -> None:
    f(["b", "a"])


if __name__ == "__main__":
    main()
