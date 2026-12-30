def same(a: str, b: str, without: tuple[str, str] | None = None) -> bool:
    return (a, b) != without


def main() -> None:
    print(same("a", "b"), same("a", "b", ("a", "b")), same("a", "b", ("a", "c")))
    pair: tuple[int, str] | None = (1, "x")
    print(pair == (1, "x"), (1, "y") == pair)


if __name__ == "__main__":
    main()
