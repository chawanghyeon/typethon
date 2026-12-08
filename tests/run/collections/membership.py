def kind(ch: str) -> str:
    if ch in "0123456789":
        return "digit"
    if ch in ("+", "-", "*", "/"):
        return "op"
    return "other"


def main() -> None:
    for c in "7*(a":
        print(c, kind(c))
    seen = [3, 5, 8]
    print(5 in seen, 4 in seen, 4 not in seen)
    words = ["kim", "lee"]
    name = "lee"
    print(name in words, "park" in words, "ee" in name, "" in name, "x" not in "abc")
    flags = [True]
    print(False in flags, 2 in (1, 2, 3), 0 not in (1, 2))


if __name__ == "__main__":
    main()
