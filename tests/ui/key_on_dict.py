def f(xs: list[str]) -> None:
    d = {"a": 2, "b": 1}
    print(sorted(d, key=lambda k: d[k]), xs)


def main() -> None:
    f(["b", "a"])


if __name__ == "__main__":
    main()
