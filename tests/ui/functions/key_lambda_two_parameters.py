def f(xs: list[str]) -> None:
    print(sorted(xs, key=lambda a, b: a))


def main() -> None:
    f(["b", "a"])


if __name__ == "__main__":
    main()
