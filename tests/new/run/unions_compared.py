def take(x: int) -> str:
    return f"int {x}"


def text(x: str) -> str:
    return f"str {x}"


def one(x: int | str | None, y: bool | None) -> str:
    if x == y:
        return f"same {x!r} {y!r}"
    return f"other {x!r}"


def two(x: str | None, y: str) -> str:
    if x == y:
        return text(x)
    if x != y:
        return "differs"
    return text(x)


def three(x: int | str, y: int | None) -> str:
    if x != y:
        return f"not {x!r}"
    return take(x)


if __name__ == "__main__":
    print(one(1, True), one(None, None), one("a", None), one(0, False))
    print(two("a", "a"), two(None, "a"), two("b", "a"))
    print(three(1, 1), three("a", 1), three(3, None))
