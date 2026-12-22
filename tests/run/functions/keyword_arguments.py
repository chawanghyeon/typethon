from dataclasses import dataclass
from typing import Self

from typethon import inout


def tags(label: str, **fields: str) -> str:
    parts = [label]
    for key in fields:
        parts.append(key + "=" + fields[key])
    return ",".join(parts)


def total(**scores: int) -> int:
    s = 0
    for v in scores.values():
        s += v
    return s


def bump(**counts: int) -> int:
    counts["extra"] = 1
    return len(counts)


def forward(prefix: str, **fields: str) -> str:
    return tags(prefix, **fields)


def joined(*parts: str, **opts: str) -> str:
    sep = opts.get("sep", "-")
    return sep.join(parts)


def wrap(*parts: str, **opts: str) -> str:
    return joined(*parts, **opts)


def pair_text(number: int, word: str) -> str:
    return f"{number}{word}"


def count(*nums: int) -> int:
    return len(nums)


@dataclass
class Log:
    lines: list[str]

    def record(self: inout[Self], event: str, **details: str) -> int:
        line = event
        for key in details:
            line += " " + key + ":" + details[key]
        self.lines.append(line)
        return len(details)


def main() -> None:
    print(tags("a"), tags("a", x="1"), tags("a", x="1", y="2"))
    print(total(), total(a=1, b=2), bump(), bump(x=5))
    extra: dict[str, str] = {"p": "1", "q": "2"}
    print(tags("a", **extra), tags("a", z="0", **extra), forward("b", **extra), forward("b"))
    print(extra)
    print(wrap("a", "b"), wrap("a", "b", sep="+"), wrap(sep="*"))
    log = Log([])
    print(log.record("start", user="ann", mode="fast"), log.record("stop"))
    print(log.lines)
    pair: tuple[int, str] = (3, "x")
    print(pair_text(*pair))
    nums = [1, 2, 3]
    print(count(*nums), count(), nums)
    clash: dict[str, str] = {"label": "x"}
    try:
        print(tags("a", **clash))
    except TypeError as e:
        print(e)
    again: dict[str, str] = {"x": "9"}
    try:
        print(tags("a", x="1", **again))
    except TypeError as e:
        print(e)
    bad: dict[str, str] = {"event": "e"}
    try:
        print(log.record("x", **bad))
    except TypeError as e:
        print(e)
    print(log.lines)


if __name__ == "__main__":
    main()
