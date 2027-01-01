def label(count: int | None, name: str | None, known: bool) -> str:
    return f"{count or '?'} {name or 0} {count if known else None} {'yes' if known else 3!r}"


def main() -> None:
    print(label(2, "a", True), label(None, None, False))
    for n in range(3):
        print(n or "zero", [n] if n > 1 else "short", n and str(n))
    print(ord(b"a"), max("b", "abc"))
    for at, letter in enumerate(iterable="ab", start=3):
        print(at, letter)
    xs = [1]
    xs += (2, 3)
    print(xs)


if __name__ == "__main__":
    main()
