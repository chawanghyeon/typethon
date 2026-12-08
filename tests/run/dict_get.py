def lookup(names: dict[int, str], ids: list[int]) -> list[str]:
    out: list[str] = []
    for i in ids:
        out.append(names.get(i, "?"))
    return out


def main() -> None:
    names = {1: "ann", 2: "bob"}
    print(lookup(names, [1, 3, 2]))
    found = names.get(2)
    if found is not None:
        print(found.upper())
    print(names.get(5), names.get(1))
    spans = {"a": (1, "x"), "b": (2, "y")}
    print(spans.get("b", (0, "")), spans.get("z", (0, "")), spans.get("z"))
    counts = {"a": 3}
    n = counts.get("a")
    m = counts.get("q")
    print(n, m, counts.get("q", 0) + 1)
    if m is None:
        print("missing")
    label = names.get(9, "none")
    label += "!"
    print(label, names)


if __name__ == "__main__":
    main()
