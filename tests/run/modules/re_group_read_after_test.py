import re

ITEM = re.compile(r"(?P<key>\w+)(?:\[(?P<index>\d+)\])?(?:=(?P<value>.*))?")
DATE = re.compile(r"(\d+)-(\d+)(-(\d+))?")


def item(text: str) -> tuple[str, int, str]:
    m = ITEM.fullmatch(text)
    if not m:
        raise ValueError(text)
    index = int(m["index"]) if m["index"] else 0
    if m.group("value") is None:
        return m["key"], index, "-"
    return m["key"], index, m.group("value").strip()


def days(text: str) -> list[int]:
    out: list[int] = []
    for m in DATE.finditer(text):
        n = int(m[1]) * 100 + int(m[2])
        if m[4]:
            n = n * 100 + int(m[4])
        if not m[3]:
            out.append(-n)
            continue
        out.append(n + len(m[3]))
    return out


def loop(lines: list[str]) -> list[str]:
    found: list[str] = []
    m = ITEM.match("start=1")
    for line in lines:
        if m and m["value"]:
            found.append(m["value"])
        m = ITEM.match(line)
        if m is not None and m["index"] is not None and int(m["index"]) > 1:
            found.append("big " + m["index"])
        while m and not m["value"]:
            m = ITEM.match("w=" + line)
        found.append(m["value"] if m and m["value"] else "none")
    return found


def later(texts: list[str]) -> list[str]:
    made = []
    for t in texts:
        m = ITEM.match(t)
        assert m
        if m["value"]:
            made.append(m["value"].upper())
        else:
            made.append(str(m["value"]))
    return made


def subbed(text: str) -> str:
    return re.sub(r"(a)|(b)", lambda m: m[1].upper() if m[1] else m[2] * 2 if m[2] else "?", text)


def either(flag: bool, text: str) -> str:
    m = re.match(r"(x)?(y)?", text) if flag else re.match(r"(y)?(x)?z", text)
    if m is None:
        return "no"
    if m[1] and m[2]:
        return m[1] + m[2]
    if m[1] or m[2]:
        return f"{m[1]} {m[2]}"
    return "none"


def main() -> None:
    for text in ("a", "b[3]= x ", "c=", "d[0]"):
        print(item(text))
    print(days("2024-05-06 1-2 3-4-5"))
    print(loop(["a[2]", "b=2", "c[1]=5"]), later(["a", "b=x", "c="]))
    print(subbed("abcab"), either(True, "xy"), either(False, "xz"), either(True, "y"), either(True, ""))


if __name__ == "__main__":
    main()
