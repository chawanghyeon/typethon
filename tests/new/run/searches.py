def shown(x: int) -> int:
    print("shown", x)
    return x


def table() -> dict[str, int]:
    print("table")
    return {"a": 1, "b": 2}


def text(word: str | None) -> str:
    if word in {"a", "b"}:
        return word.upper()
    if word not in table():
        return "none"
    return word


def replaced(word: str | None) -> str:
    if word in [word := None, "a"]:
        return f"{word}"
    return f"not {word}"


def main() -> None:
    d = table()
    print(shown(1) in range(0, 5, shown(2)), 4 in range(0, 5, 2), 5 in range(5, -1, -5), -1 not in range(-1))
    print("a" in d.keys(), 2 in d.values(), ("a", 1) in d.items(), ("a", 2) not in d.items())
    print(shown(1) in [shown(1)], None in (1, None), "x" in ("y", None))
    print(text("a"), text("c"), text(None), replaced("a"), replaced("b"))
    e = {"b": 0, "c": 0}
    print(sorted(d.keys() | e.keys()), sorted(d.keys() & e.keys()), sorted(d.keys() - e.keys()))
    print(sorted(d.keys() ^ {"a", "z"}), sorted({"q"} | d.keys()), d.keys() == {"a", "b"}, d.keys() < e.keys())
    x = 1
    print(x + shown(x := 2), x == shown(x := 3), x in [shown(x := 4)], x)


if __name__ == "__main__":
    main()
