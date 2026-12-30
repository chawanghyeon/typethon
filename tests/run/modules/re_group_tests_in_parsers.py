import re


def f(text: str) -> str:
    m = re.search(r"(?P<n>\d+)?(?P<u>[a-z]+)?$", text)
    if m is None:
        return "none"
    if m["n"] is None and m["u"] is None:
        return "empty"
    if m["n"] is None:
        return str(m["u"]).upper()
    size = int(m["n"])
    unit = m["u"] if m["u"] is not None else "b"
    return unit * size


def g(lines: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    section = ""
    for line in lines:
        m = re.match(r"\[(\w+)\]|(\w+)\s*=\s*(\w+)?|(#.*)", line)
        if not m or m[4]:
            continue
        if m[1]:
            section = m[1]
            out.setdefault(section, [])
        elif m[2] and m[3]:
            out[section].append(m[2] + ":" + m[3])
        elif m[2]:
            out[section].append(m[2])
    return out


def h(text: str) -> tuple[int, int | None]:
    if (m := re.fullmatch(r"(\d+)(?:\.(\d+))?", text)) and m[2]:
        return int(m[1]), int(m[2])
    return (int(m[1]), None) if m else (0, None)


def main() -> None:
    print(f("12ab") == "ab" * 12, f("3"), f("abc"), f("-"))
    print(g(["[a]", "x = 1", "# no", "y =", "[b]", "zz=3", "?"]))
    print(h("1.2"), h("3"), h("x"))


if __name__ == "__main__":
    main()
