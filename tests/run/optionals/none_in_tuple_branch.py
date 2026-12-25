def expiry(text: str) -> tuple[str | None, str | None]:
    if "/" in text:
        month, year = text[:2], text[3:]
    else:
        month, year = None, None
    return month, year


def bounds(kind: str) -> str:
    low, high = 0, 9
    if kind == "open":
        low, high = 1, None
    return f"{low}..{high}"


def sides(known: bool) -> str:
    left, right = None, None
    if known:
        left, right = "l", "r"
    return f"{left} {right}"


def main() -> None:
    print(expiry("04/27"), expiry("none"))
    print(bounds("open"), bounds("closed"))
    print(sides(True), sides(False))


if __name__ == "__main__":
    main()
