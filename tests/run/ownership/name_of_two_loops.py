def read(n: int) -> dict[str, str]:
    return {"n": str(n)}


def rows(names: list[str], given: list[tuple[str, dict[str, str]]]) -> int:
    found: dict[str, dict[str, str]] = {}
    for name in names:
        try:
            fm = read(len(name))
        except OSError:
            fm = {}
        found[name] = fm
    total = len(found)
    for i, (name, fm) in enumerate(given):
        print(i, name, fm.get("a"))
        total += len(fm)
    return total


def pairs(names: list[str], given: list[tuple[str, dict[str, str]]]) -> int:
    found: dict[str, dict[str, str]] = {}
    for name in names:
        fm = read(len(name))
        found[name] = fm
    total = len(found)
    for pair in given:
        name, fm = pair
        print(name, fm.get("a"))
        total += len(fm)
    return total


def main() -> None:
    print(rows(["a"], [("b", {"a": "1"}), ("a", {})]))
    print(pairs(["a"], [("b", {"a": "1"}), ("a", {})]))


if __name__ == "__main__":
    main()
