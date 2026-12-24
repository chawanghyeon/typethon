def label(build: int | None, tag: str | None, ratio: float, known: bool) -> str:
    first = f"build {build or '?'} {tag or 0}"
    second = f"{ratio if known else 'n/a'} {build if known else None} {'yes' if known else 3!r}"
    return f"{first} | {second} | {(build or 'none') if known else ratio}"


def number(digits: str | None) -> int:
    held: int | str = digits or 7
    print(int(held), float(held))
    return int(digits or 0) + 1


def main() -> None:
    print(label(12, "beta", 0.5, True))
    print(label(None, None, 1.25, False))
    print(number("41"), number(None), str("a" if len("ab") > 3 else 4) + "!")
    for n in range(3):
        print(n or "zero", n if n % 2 else None, [n] if n > 1 else "short")


if __name__ == "__main__":
    main()
