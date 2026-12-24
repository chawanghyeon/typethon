def firsts(words: list[str]) -> list[str]:
    names, used = [], set()
    for w in words:
        if w not in used:
            used.add(w)
            names.append(w)
    return names


def counted(words: list[str]) -> dict[str, int]:
    found = {}
    for w in words:
        if w not in found:
            found[w] = 0
        found[w] += 1
    return found


def main() -> None:
    seen = {}
    if "a" in seen:
        print("yes")
    seen["a"] = True
    out = []
    print(len(out), len(seen))
    out.append(1)
    print(firsts(["b", "a", "b"]), counted(["x", "y", "x"]), out)
    for name in dict.fromkeys(["b", "a", "b"]):
        print(name)
    print([n.upper() for n in dict.fromkeys(["b", "a", "b"])])


if __name__ == "__main__":
    main()
