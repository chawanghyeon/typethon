import re
from collections.abc import Iterator
from dataclasses import dataclass

DATE = re.compile(r"(?P<year>\d{4})-(?P<month>\d\d)(?:-(?P<day>\d\d))?")
HEADING = re.compile(r"(#+)\s+(.*)")
ITEM = re.compile(r"-\s+(\w+)(?:\s*=\s*(\d+))?")
SETTING = re.compile(r"(\w+)=(\w*)")
EITHER = re.compile(r"(\d+)|([a-z]+)")
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")


@dataclass
class Version:
    major: int
    minor: int
    patch: int


def year_and_month(text: str) -> tuple[int, int]:
    m = DATE.search(text)
    if m is None:
        return (0, 0)
    return int(m.group("year")), int(m["month"])


def day(text: str) -> int:
    m = DATE.search(text)
    if m is None:
        return -1
    found = m.group("day")
    return 1 if found is None else int(found)


def shown(lines: list[str]) -> list[str]:
    out: list[str] = []
    for line in lines:
        m = HEADING.match(line)
        if m:
            out.append(f"h{len(m.group(1))} {m.group(2).upper()}")
            continue
        m = ITEM.match(line)
        if m:
            count = m.group(2)
            out.append(m.group(1) + ("" if count is None else " x" + count))
            continue
        if (m := SETTING.fullmatch(line)) and len(m[1]) > 1:
            key, value = m.groups()
            out.append(key.lower() + ":" + value)
        else:
            out.append("?")
    return out


def swapped(m: re.Match[str]) -> str:
    key, value = m.group(1), m.group(2)
    return m.group() if key is None or value is None else value.title() + "=" + key


def total(first: str, second: str, third: str) -> int:
    return int(first) + int(second) + int(third)


def version(text: str) -> Version | None:
    m = re.fullmatch(VERSION, text)
    return None if m is None else Version(*map(int, m.groups()))


def tokens(text: str) -> Iterator[tuple[int, str]]:
    for i, m in enumerate(re.finditer(r"\s*(\w+|[^\w\s])", text)):
        yield i, m.group(1)


def pairs(text: str) -> tuple[str, str]:
    m = SETTING.search(text)
    if m is None:
        return ("", "")
    return m.groups()  # type: ignore


def main() -> None:
    print(year_and_month("on 2024-05-17"), year_and_month("no date"), day("2024-05"), day("2024-05-17"))
    print(shown(["# one two", "- pear", "- fig = 3", "Name=ada", "a=b", "!!"]))
    print(SETTING.sub(swapped, "a=bc d=ef"), SETTING.sub(lambda m: m.group(1) * 2, "a=bc d=ef"))
    print(version("1.20.3"), version("1.2"))
    print(list(tokens("a + bc*2")), pairs("x key=value"))
    m = VERSION.search("v3.11.4")
    if m is not None:
        major, minor, _ = map(int, m.groups())
        print(major * 100 + minor, total(*m.groups()), m.groups(), m.group(1, 3), m.group(0), m[0])
        print(".".join(m.groups()), [int(g) for g in m.groups()], sum(int(g) for g in m.groups()))
        print(*m.groups())
    d = DATE.search("2024-05")
    if d is not None:
        print(d.groups(), d.groups("01"), d.groupdict(), d.group("year", "day"))
        year, month, rest = d.groups("01")
        print(year + "/" + month + "/" + rest)
    s = SETTING.search("key=value")
    if s is not None:
        found = s.groupdict()
        print(found, s.groupdict())
        first, second = s.groups()
        print(first.upper(), second.upper())
    matches = list(SETTING.finditer("a=1 b=2"))
    print(len(matches), matches[1].group(1) + matches[-1].group(2), [x.group(2) + "!" for x in matches])
    print({x.group(1): int(x.group(2)) for x in SETTING.finditer("a=1 b=2")})
    for key, value in SETTING.findall("a=1 b=2"):
        print(key + value)
    print(dict(SETTING.findall("a=1 b=2")), SETTING.findall("a=1"))
    print(["".join(t) for t in EITHER.findall("1 ab 2")], [a or b for a, b in EITHER.findall("1 ab 2")])
    for e in EITHER.finditer("1 ab"):
        number = e.group(1)
        print("word" if number is None else number, e.group(2))
    print([piece.upper() for piece in re.split(r"([,;])", "a,b;c")])
    both = ITEM.match("x")
    if both is None:
        both = HEADING.match("## y")
    if both is not None:
        print(both.group(1), both.group(2))
    nested = re.match(r"(?=(\w+))((a|b)+)(?>(\d))(c)?", "ab1")
    if nested is not None:
        print(nested.group(1).upper(), nested.group(2).upper(), nested.group(3).upper())
        print(int(nested.group(4)), nested[5])


if __name__ == "__main__":
    main()
