def doubled(n: int) -> int:
    return n * 2


def look(x: int | str | None) -> str:
    if isinstance(x, str):
        return f"text {x}"
    if not x:
        return f"empty {x!r}"
    return f"number {doubled(x) + 1}"


def number_or_text(x: int | str) -> str:
    return f"{x!r}"


def same(x: int | str | bytes | None, y: int | str | bytes) -> str:
    if isinstance(x, bytes):
        return "bytes"
    if x == y:
        return f"same {number_or_text(x)}"
    return "other"


def main() -> None:
    print(look(None), look(0), look(4), look(""), look("a"))
    print(same(1, 1), same("a", "a"), same(None, 2), same(b"a", b"a"))


if __name__ == "__main__":
    main()
