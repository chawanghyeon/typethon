from typethon.middle.natives import Native
from typethon.middle.types import BYTES, INT, STR, ListT

RE_MODULE, RE_RUN_TIME, REGEX_BUILD = "text/re_module.h", "text/re_run_time.h", "text/regex_build.h"
NATIVES = {
    "rx_scan": (Native((INT, STR, INT, INT, INT, INT), ListT(INT), "tt_rx_scan", (RE_MODULE,)),),
    "rx_info": (Native((INT, INT), INT, "tt_rx_info", (RE_MODULE,)),),
    "rx_text": (Native((INT, INT, INT), STR, "tt_rx_text", (RE_MODULE,)),),
    "rx_group": (Native((INT, STR), INT, "tt_rx_group", (RE_MODULE,)),),
    "rx_compile": (Native((STR, INT), BYTES, "tt_rx_compile", (REGEX_BUILD,)),),
    "rx_problem": (Native((BYTES,), STR, "tt_rx_problem", (REGEX_BUILD,)),),
    "rx_place": (Native((BYTES,), INT, "tt_rx_place", (REGEX_BUILD,)),),
    "rx_run_made": (Native((BYTES, STR, INT, INT, INT, INT), ListT(INT), "tt_rx_run_made", (RE_RUN_TIME,)),),
    "rx_made_info": (Native((BYTES, INT), INT, "tt_rx_made_info", (RE_RUN_TIME,)),),
    "rx_made_text": (Native((BYTES, INT), STR, "tt_rx_made_text", (RE_RUN_TIME,)),),
}
IMPORTS = "from collections.abc import Callable, Iterator\nfrom typing import Self\nfrom typethon import inout, own\n"
LAST = 9223372036854775807
ROWS = """

def ttw__re_findall{count}(pid: int, string: str, pos: int, endpos: int) -> list[{row}]:
    found: list[{row}] = []
    for parts in ttw__re_findalln(pid, string, pos, endpos):
        found.append(({parts}))
    return found
"""
ERROR = """
class ReError(Exception):
    pass
"""
PATTERN = """

class RePattern:
    def __init__(self, pid: int) -> None:
        self.pid: int = pid

    @property
    def pattern(self) -> str:
        return ttw__native_rx_text(self.pid, 0, 0)

    @property
    def groups(self) -> int:
        return ttw__native_rx_info(self.pid, 0)

    @property
    def flags(self) -> int:
        return ttw__native_rx_info(self.pid, 1)

    def match(self, string: str, pos: int = 0, endpos: int = 9223372036854775807) -> ReMatch | None:
        return ttw__re_first(self.pid, string, pos, endpos, 0)

    def fullmatch(self, string: str, pos: int = 0, endpos: int = 9223372036854775807) -> ReMatch | None:
        return ttw__re_first(self.pid, string, pos, endpos, 1)

    def search(self, string: str, pos: int = 0, endpos: int = 9223372036854775807) -> ReMatch | None:
        return ttw__re_first(self.pid, string, pos, endpos, 2)

    def finditer(self, string: str, pos: int = 0, endpos: int = 9223372036854775807) -> Iterator[ReMatch]:
        spans = ttw__native_rx_scan(self.pid, string, pos, endpos, 3, 0)
        stride = 2 * ttw__native_rx_info(self.pid, 0) + 3
        at = 0
        while at < len(spans):
            yield ttw__re_made(self.pid, string, spans, at)
            at += stride
"""
PRELUDE = r"""

class ReMatch:
    def __init__(self, pid: int, spans: own[list[int]], texts: own[list[str]], last: int) -> None:
        self.pid: int = pid
        self.spans: list[int] = spans
        self.texts: list[str] = texts
        self.last: int = last

    def slot(self, which: int) -> int:
        if which < 0 or which >= len(self.spans) // 2:
            raise IndexError("no such group")
        return which

    def name_of(self, which: int) -> str:
        if self.pid >= 0:
            return ttw__native_rx_text(self.pid, 1, which)
        return str(self.texts[len(self.spans) // 2 + which])

    def named(self, name: str) -> int:
        if self.pid >= 0:
            k = ttw__native_rx_group(self.pid, name)
            if k > 0:
                return k
        elif name != "":
            for i in range(1, len(self.spans) // 2):
                if self.name_of(i) == name:
                    return i
        raise IndexError("no such group")

    def group(self, which: int = 0) -> str | None:
        k = self.slot(which)
        if self.spans[2 * k] < 0:
            return None
        return str(self.texts[k])

    def whole(self) -> str:
        return str(self.texts[0])

    def taken(self, which: int) -> str:
        return str(self.texts[which])

    def group_or(self, which: int, default: str) -> str:
        if self.spans[2 * which] < 0:
            return str(default)
        return str(self.texts[which])

    def all_groups(self) -> tuple[str, ...]:
        found: list[str] = []
        for k in range(1, len(self.texts)):
            found.append(str(self.texts[k]))
        return tuple(found)

    def all_named(self) -> dict[str, str]:
        found: dict[str, str] = {}
        for k in range(1, len(self.texts)):
            name = ttw__native_rx_text(self.pid, 1, k)
            if name != "":
                found[name] = str(self.texts[k])
        return found

    def group_named(self, name: str) -> str | None:
        return self.group(self.named(name))

    def __getitem__(self, which: int) -> str | None:
        return self.group(which)

    def groups(self, default: str | None = None) -> tuple[str | None, ...]:
        found: list[str | None] = []
        for k in range(1, len(self.spans) // 2):
            if self.spans[2 * k] < 0:
                found.append(default)
            else:
                found.append(str(self.texts[k]))
        return tuple(found)

    def groupdict(self, default: str | None = None) -> dict[str, str | None]:
        found: dict[str, str | None] = {}
        for k in range(1, len(self.spans) // 2):
            name = self.name_of(k)
            if name != "":
                if self.spans[2 * k] < 0:
                    found[name] = default
                else:
                    found[name] = str(self.texts[k])
        return found

    def start(self, which: int = 0) -> int:
        return self.spans[2 * self.slot(which)]

    def end(self, which: int = 0) -> int:
        return self.spans[2 * self.slot(which) + 1]

    def span(self, which: int = 0) -> tuple[int, int]:
        k = 2 * self.slot(which)
        return (self.spans[k], self.spans[k + 1])

    def start_named(self, name: str) -> int:
        return self.start(self.named(name))

    def end_named(self, name: str) -> int:
        return self.end(self.named(name))

    def span_named(self, name: str) -> tuple[int, int]:
        return self.span(self.named(name))

    @property
    def lastindex(self) -> int | None:
        if self.last < 0:
            return None
        return self.last

    @property
    def lastgroup(self) -> str | None:
        if self.last < 0:
            return None
        name = self.name_of(self.last)
        if name == "":
            return None
        return name

    def __repr__(self) -> str:
        return f"<re.Match object; span=({self.spans[0]}, {self.spans[1]}), match={repr(self.texts[0])[:50]}>"


def ttw__re_match(pid: int, count: int, string: str, spans: list[int], at: int) -> ReMatch:
    marks: list[int] = []
    texts: list[str] = []
    for k in range(count):
        a = spans[at + 2 * k]
        b = spans[at + 2 * k + 1]
        if a < 0 or b < 0:
            marks.append(-1)
            marks.append(-1)
            texts.append("")
        else:
            marks.append(a)
            marks.append(b)
            texts.append(string[a:b])
    return ReMatch(pid, marks, texts, spans[at + 2 * count])


def ttw__re_made(pid: int, string: str, spans: list[int], at: int) -> ReMatch:
    return ttw__re_match(pid, ttw__native_rx_info(pid, 0) + 1, string, spans, at)


def ttw__re_first(pid: int, string: str, pos: int, endpos: int, mode: int) -> ReMatch | None:
    spans = ttw__native_rx_scan(pid, string, pos, endpos, mode, 1)
    if len(spans) == 0:
        return None
    return ttw__re_made(pid, string, spans, 0)


def ttw__re_iter(pid: int, string: str, pos: int, endpos: int) -> Iterator[ReMatch]:
    spans = ttw__native_rx_scan(pid, string, pos, endpos, 3, 0)
    stride = 2 * ttw__native_rx_info(pid, 0) + 3
    at = 0
    while at < len(spans):
        yield ttw__re_made(pid, string, spans, at)
        at += stride


def ttw__re_findall1(pid: int, string: str, pos: int, endpos: int, which: int) -> list[str]:
    spans = ttw__native_rx_scan(pid, string, pos, endpos, 3, 0)
    stride = 2 * ttw__native_rx_info(pid, 0) + 3
    found: list[str] = []
    at = 0
    while at < len(spans):
        a = spans[at + 2 * which]
        b = spans[at + 2 * which + 1]
        if a < 0 or b < 0:
            found.append("")
        else:
            found.append(string[a:b])
        at += stride
    return found


def ttw__re_findalln(pid: int, string: str, pos: int, endpos: int) -> list[tuple[str, ...]]:
    spans = ttw__native_rx_scan(pid, string, pos, endpos, 3, 0)
    count = ttw__native_rx_info(pid, 0)
    stride = 2 * count + 3
    found: list[tuple[str, ...]] = []
    at = 0
    while at < len(spans):
        parts: list[str] = []
        for k in range(1, count + 1):
            a = spans[at + 2 * k]
            b = spans[at + 2 * k + 1]
            if a < 0 or b < 0:
                parts.append("")
            else:
                parts.append(string[a:b])
        found.append(tuple(parts))
        at += stride
    return found


def ttw__re_split_all(pid: int, string: str, maxsplit: int) -> list[str]:
    spans = ttw__native_rx_scan(pid, string, 0, 9223372036854775807, 3, maxsplit)
    count = ttw__native_rx_info(pid, 0)
    stride = 2 * count + 3
    pieces: list[str] = []
    last = 0
    at = 0
    while at < len(spans):
        pieces.append(string[last:spans[at]])
        last = spans[at + 1]
        for k in range(1, count + 1):
            pieces.append(string[spans[at + 2 * k]:spans[at + 2 * k + 1]])
        at += stride
    pieces.append(string[last:])
    return pieces


def ttw__re_splitg(pid: int, string: str, maxsplit: int) -> list[str | None]:
    spans = ttw__native_rx_scan(pid, string, 0, 9223372036854775807, 3, maxsplit)
    count = ttw__native_rx_info(pid, 0)
    stride = 2 * count + 3
    pieces: list[str | None] = []
    last = 0
    at = 0
    while at < len(spans):
        pieces.append(string[last:spans[at]])
        last = spans[at + 1]
        for k in range(1, count + 1):
            a = spans[at + 2 * k]
            b = spans[at + 2 * k + 1]
            if a < 0 or b < 0:
                pieces.append(None)
            else:
                pieces.append(string[a:b])
        at += stride
    pieces.append(string[last:])
    return pieces


def ttw__re_filled(string: str, spans: list[int], stride: int, lits: list[str], refs: list[int]) -> tuple[str, int]:
    out: list[str] = []
    last = 0
    at = 0
    made = 0
    while at < len(spans):
        out.append(string[last:spans[at]])
        out.append(lits[0])
        for k in range(len(refs)):
            a = spans[at + 2 * refs[k]]
            b = spans[at + 2 * refs[k] + 1]
            if a >= 0 and b >= 0:
                out.append(string[a:b])
            out.append(lits[k + 1])
        last = spans[at + 1]
        at += stride
        made += 1
    out.append(string[last:])
    return ("".join(out), made)


def ttw__re_subn_t(pid: int, string: str, lits: list[str], refs: list[int], count: int) -> tuple[str, int]:
    spans = ttw__native_rx_scan(pid, string, 0, 9223372036854775807, 3, count)
    return ttw__re_filled(string, spans, 2 * ttw__native_rx_info(pid, 0) + 3, lits, refs)


def ttw__re_subn_f(pid: int, repl: Callable[[ReMatch], str], string: str, count: int) -> tuple[str, int]:
    spans = ttw__native_rx_scan(pid, string, 0, 9223372036854775807, 3, count)
    stride = 2 * ttw__native_rx_info(pid, 0) + 3
    out: list[str] = []
    last = 0
    at = 0
    made = 0
    while at < len(spans):
        out.append(string[last:spans[at]])
        out.append(repl(ttw__re_made(pid, string, spans, at)))
        last = spans[at + 1]
        at += stride
        made += 1
    out.append(string[last:])
    return ("".join(out), made)


def ttw__re_escape(text: str) -> str:
    out: list[str] = []
    for c in text:
        if c in "()[]{}?*+-|^$\\.&~# \t\n\r\v\f":
            out.append("\\")
        out.append(c)
    return "".join(out)
"""


def findall_source(count: int) -> str:
    row = f"tuple[{', '.join(['str'] * count)}]"
    parts = ", ".join(f"str(parts[{k}])" for k in range(count))
    return ROWS.format(count=count, row=row, parts=parts)
