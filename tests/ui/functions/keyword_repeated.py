def tagged(name: str, **rest: int) -> str:
    return f"{name} {rest}"


def plain(name: str) -> str:
    return name


def main() -> None:
    print(tagged(name="a", name="b"))
    print(tagged("a", size=1, size=2))
    print(plain(name="a", name="b"))
    print(tagged("a", size=1, width=2))


if __name__ == "__main__":
    main()
