from string import Template

from typethon.middle.natives import Native
from typethon.middle.types import BYTES, INT, STR, ListT

RE_MODULE, RE_RUN_TIME, REGEX_BUILD = "text/re_module.h", "text/re_run_time.h", "text/regex_build.h"
RE_SCAN, RE_SCAN_MADE = "text/re_scan.h", "text/re_scan_made.h"
NATIVES = {
    "rx_scan": (Native((INT, STR, INT, INT, INT, INT), ListT(INT), "tt_rx_scan", (RE_SCAN,)),),
    "rx_scan_bytes": (Native((INT, BYTES, INT, INT, INT, INT), ListT(INT), "tt_rx_scan_bytes", (RE_SCAN,)),),
    "rx_info": (Native((INT, INT), INT, "tt_rx_info", (RE_MODULE,)),),
    "rx_text": (Native((INT, INT, INT), STR, "tt_rx_text", (RE_MODULE,)),),
    "rx_bytes": (Native((INT,), BYTES, "tt_rx_bytes", (RE_MODULE,)),),
    "rx_group": (Native((INT, STR), INT, "tt_rx_group", (RE_MODULE,)),),
    "rx_compile": (Native((STR, INT), BYTES, "tt_rx_compile", (REGEX_BUILD,)),),
    "rx_problem": (Native((BYTES,), STR, "tt_rx_problem", (REGEX_BUILD,)),),
    "rx_place": (Native((BYTES,), INT, "tt_rx_place", (REGEX_BUILD,)),),
    "rx_run_made": (Native((BYTES, STR, INT, INT, INT, INT), ListT(INT), "tt_rx_run_made", (RE_SCAN_MADE,)),),
    "rx_made_info": (Native((BYTES, INT), INT, "tt_rx_made_info", (RE_RUN_TIME,)),),
    "rx_made_text": (Native((BYTES, INT), STR, "tt_rx_made_text", (RE_RUN_TIME,)),),
}
IMPORTS = "from collections.abc import Callable, Iterator\nfrom typing import Self\nfrom typethon import inout, own\n"
LAST = 9223372036854775807
ROWS = """

def ${re}_findall${count}(pid: int, string: $T, pos: int, endpos: int) -> list[${row}]:
    found: list[${row}] = []
    for parts in ${re}_findalln(pid, string, pos, endpos):
        found.append((${parts}))
    return found
"""
ERROR = """
class ReError(Exception):
    pass
"""
PATTERN = """

class $Pattern:
    def __init__(self, *, ttw__pid: int) -> None:
        self.ttw__pid: int = ttw__pid

    @property
    def pattern(self) -> $T:
        return ${spelled}

    @property
    def groups(self) -> int:
        return ttw__native_rx_info(self.ttw__pid, 0)

    @property
    def flags(self) -> int:
        return ttw__native_rx_info(self.ttw__pid, 1)

    def match(self, string: $T, pos: int = 0, endpos: int = 9223372036854775807) -> $Match | None:
        return ${re}_first(self.ttw__pid, string, pos, endpos, 0)

    def fullmatch(self, string: $T, pos: int = 0, endpos: int = 9223372036854775807) -> $Match | None:
        return ${re}_first(self.ttw__pid, string, pos, endpos, 1)

    def search(self, string: $T, pos: int = 0, endpos: int = 9223372036854775807) -> $Match | None:
        return ${re}_first(self.ttw__pid, string, pos, endpos, 2)

    def finditer(self, string: $T, pos: int = 0, endpos: int = 9223372036854775807) -> Iterator[$Match]:
        spans = ${scan}(self.ttw__pid, string, pos, endpos, 3, 0)
        stride = 2 * ttw__native_rx_info(self.ttw__pid, 0) + 3
        at = 0
        while at < len(spans):
            yield ${re}_made(self.ttw__pid, string, spans, at)
            at += stride
"""
MATCHING = r"""

class $Match:
    def __init__(self, *, ttw__pid: int, ttw__spans: own[list[int]], ttw__texts: own[list[$T]], ttw__last: int) -> None:
        self.ttw__pid: int = ttw__pid
        self.ttw__spans: list[int] = ttw__spans
        self.ttw__texts: list[$T] = ttw__texts
        self.ttw__last: int = ttw__last

    def ttw__slot(self, which: int) -> int:
        if which < 0 or which >= len(self.ttw__spans) // 2:
            raise IndexError("no such group")
        return which

${names}
    def group(self, which: int = 0) -> $T | None:
        k = self.ttw__slot(which)
        if self.ttw__spans[2 * k] < 0:
            return None
        return $T(self.ttw__texts[k])

    def ttw__whole(self) -> $T:
        return $T(self.ttw__texts[0])

    def ttw__taken(self, which: int) -> $T:
        return $T(self.ttw__texts[which])

    def ttw__group_or(self, which: int, default: $T) -> $T:
        if self.ttw__spans[2 * which] < 0:
            return $T(default)
        return $T(self.ttw__texts[which])

    def ttw__all_groups(self) -> tuple[$T, ...]:
        found: list[$T] = []
        for k in range(1, len(self.ttw__texts)):
            found.append($T(self.ttw__texts[k]))
        return tuple(found)

    def ttw__all_named(self) -> dict[str, $T]:
        found: dict[str, $T] = {}
        for k in range(1, len(self.ttw__texts)):
            name = ttw__native_rx_text(self.ttw__pid, 1, k)
            if name != "":
                found[name] = $T(self.ttw__texts[k])
        return found

    def ttw__group_named(self, name: str) -> $T | None:
        return self.group(self.ttw__named(name))

    def __getitem__(self, which: int) -> $T | None:
        return self.group(which)

    def groups(self, default: $T | None = None) -> tuple[$T | None, ...]:
        found: list[$T | None] = []
        for k in range(1, len(self.ttw__spans) // 2):
            if self.ttw__spans[2 * k] < 0:
                found.append(default)
            else:
                found.append($T(self.ttw__texts[k]))
        return tuple(found)

    def groupdict(self, default: $T | None = None) -> dict[str, $T | None]:
        found: dict[str, $T | None] = {}
        for k in range(1, len(self.ttw__spans) // 2):
            name = self.ttw__name_of(k)
            if name != "":
                if self.ttw__spans[2 * k] < 0:
                    found[name] = default
                else:
                    found[name] = $T(self.ttw__texts[k])
        return found

    def start(self, which: int = 0) -> int:
        return self.ttw__spans[2 * self.ttw__slot(which)]

    def end(self, which: int = 0) -> int:
        return self.ttw__spans[2 * self.ttw__slot(which) + 1]

    def span(self, which: int = 0) -> tuple[int, int]:
        k = 2 * self.ttw__slot(which)
        return (self.ttw__spans[k], self.ttw__spans[k + 1])

    def ttw__start_named(self, name: str) -> int:
        return self.start(self.ttw__named(name))

    def ttw__end_named(self, name: str) -> int:
        return self.end(self.ttw__named(name))

    def ttw__span_named(self, name: str) -> tuple[int, int]:
        return self.span(self.ttw__named(name))

    @property
    def lastindex(self) -> int | None:
        if self.ttw__last < 0:
            return None
        return self.ttw__last

    @property
    def lastgroup(self) -> str | None:
        if self.ttw__last < 0:
            return None
        name = self.ttw__name_of(self.ttw__last)
        if name == "":
            return None
        return name

    def __repr__(self) -> str:
        start, stop = self.ttw__spans[0], self.ttw__spans[1]
        return f"<re.Match object; span=({start}, {stop}), match={repr(self.ttw__texts[0])[:50]}>"


def ${re}_match(pid: int, count: int, string: $T, spans: list[int], at: int) -> $Match:
    marks: list[int] = []
    texts: list[$T] = []
    for k in range(count):
        a = spans[at + 2 * k]
        b = spans[at + 2 * k + 1]
        if a < 0 or b < 0:
            marks.append(-1)
            marks.append(-1)
            texts.append(${empty})
        else:
            marks.append(a)
            marks.append(b)
            texts.append(string[a:b])
    return $Match(ttw__pid=pid, ttw__spans=marks, ttw__texts=texts, ttw__last=spans[at + 2 * count])


def ${re}_made(pid: int, string: $T, spans: list[int], at: int) -> $Match:
    return ${re}_match(pid, ttw__native_rx_info(pid, 0) + 1, string, spans, at)


def ${re}_first(pid: int, string: $T, pos: int, endpos: int, mode: int) -> $Match | None:
    spans = ${scan}(pid, string, pos, endpos, mode, 1)
    if len(spans) == 0:
        return None
    return ${re}_made(pid, string, spans, 0)


def ${re}_iter(pid: int, string: $T, pos: int, endpos: int) -> Iterator[$Match]:
    spans = ${scan}(pid, string, pos, endpos, 3, 0)
    stride = 2 * ttw__native_rx_info(pid, 0) + 3
    at = 0
    while at < len(spans):
        yield ${re}_made(pid, string, spans, at)
        at += stride


def ${re}_findall1(pid: int, string: $T, pos: int, endpos: int, which: int) -> list[$T]:
    spans = ${scan}(pid, string, pos, endpos, 3, 0)
    stride = 2 * ttw__native_rx_info(pid, 0) + 3
    found: list[$T] = []
    at = 0
    while at < len(spans):
        a = spans[at + 2 * which]
        b = spans[at + 2 * which + 1]
        if a < 0 or b < 0:
            found.append(${empty})
        else:
            found.append(string[a:b])
        at += stride
    return found


def ${re}_findalln(pid: int, string: $T, pos: int, endpos: int) -> list[tuple[$T, ...]]:
    spans = ${scan}(pid, string, pos, endpos, 3, 0)
    count = ttw__native_rx_info(pid, 0)
    stride = 2 * count + 3
    found: list[tuple[$T, ...]] = []
    at = 0
    while at < len(spans):
        parts: list[$T] = []
        for k in range(1, count + 1):
            a = spans[at + 2 * k]
            b = spans[at + 2 * k + 1]
            if a < 0 or b < 0:
                parts.append(${empty})
            else:
                parts.append(string[a:b])
        found.append(tuple(parts))
        at += stride
    return found


def ${re}_split_all(pid: int, string: $T, maxsplit: int) -> list[$T]:
    spans = ${scan}(pid, string, 0, 9223372036854775807, 3, maxsplit)
    count = ttw__native_rx_info(pid, 0)
    stride = 2 * count + 3
    pieces: list[$T] = []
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


def ${re}_splitg(pid: int, string: $T, maxsplit: int) -> list[$T | None]:
    spans = ${scan}(pid, string, 0, 9223372036854775807, 3, maxsplit)
    count = ttw__native_rx_info(pid, 0)
    stride = 2 * count + 3
    pieces: list[$T | None] = []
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


def ${re}_filled(string: $T, spans: list[int], stride: int, lits: list[$T], refs: list[int]) -> tuple[$T, int]:
    out: list[$T] = []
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
    return (${empty}.join(out), made)


def ${re}_subn_t(pid: int, string: $T, lits: list[$T], refs: list[int], count: int) -> tuple[$T, int]:
    spans = ${scan}(pid, string, 0, 9223372036854775807, 3, count)
    return ${re}_filled(string, spans, 2 * ttw__native_rx_info(pid, 0) + 3, lits, refs)


def ${re}_subn_f(pid: int, repl: Callable[[$Match], $T], string: $T, count: int) -> tuple[$T, int]:
    spans = ${scan}(pid, string, 0, 9223372036854775807, 3, count)
    stride = 2 * ttw__native_rx_info(pid, 0) + 3
    out: list[$T] = []
    last = 0
    at = 0
    made = 0
    while at < len(spans):
        out.append(string[last:spans[at]])
        out.append(repl(${re}_made(pid, string, spans, at)))
        last = spans[at + 1]
        at += stride
        made += 1
    out.append(string[last:])
    return (${empty}.join(out), made)
"""
NAMES = """\
    def ttw__name_of(self, which: int) -> str:
        if self.ttw__pid >= 0:
            return ttw__native_rx_text(self.ttw__pid, 1, which)
        return str(self.ttw__texts[len(self.ttw__spans) // 2 + which])

    def ttw__named(self, name: str) -> int:
        if self.ttw__pid >= 0:
            k = ttw__native_rx_group(self.ttw__pid, name)
            if k > 0:
                return k
        elif name != "":
            for i in range(1, len(self.ttw__spans) // 2):
                if self.ttw__name_of(i) == name:
                    return i
        raise IndexError("no such group")
"""
NAMES_OF_BYTES = """\
    def ttw__name_of(self, which: int) -> str:
        return ttw__native_rx_text(self.ttw__pid, 1, which)

    def ttw__named(self, name: str) -> int:
        k = ttw__native_rx_group(self.ttw__pid, name)
        if k <= 0:
            raise IndexError("no such group")
        return k
"""
METHODS_OF_BYTES = """
    def findall(self, string: bytes, pos: int = 0, endpos: int = 9223372036854775807) -> list[bytes]:
        if self.groups > 1:
            raise ReError("findall gives a list of bytes, and this pattern has more than one group: use finditer")
        return ttw__reb_findall1(self.ttw__pid, string, pos, endpos, self.groups)

    def split(self, string: bytes, maxsplit: int = 0) -> list[bytes]:
        pieces: list[bytes] = []
        for piece in ttw__reb_splitg(self.ttw__pid, string, maxsplit):
            if piece is None:
                raise ReError("split gives a list of bytes, and a group of this pattern took no part in a match")
            pieces.append(piece)
        return pieces

    def subn(self, repl: Callable[[ReBytesMatch], bytes], string: bytes, count: int = 0) -> tuple[bytes, int]:
        return ttw__reb_subn_f(self.ttw__pid, repl, string, count)

    def sub(self, repl: Callable[[ReBytesMatch], bytes], string: bytes, count: int = 0) -> bytes:
        return ttw__reb_subn_f(self.ttw__pid, repl, string, count)[0]
"""
ESCAPE = r"""

def ttw__re_escape(text: str) -> str:
    out: list[str] = []
    for c in text:
        if c in "()[]{}?*+-|^$\\.&~# \t\n\r\v\f":
            out.append("\\")
        out.append(c)
    return "".join(out)


def ttw__reb_escape(text: bytes) -> bytes:
    out: list[int] = []
    for c in text:
        if c in b"()[]{}?*+-|^$\\.&~# \t\n\r\v\f":
            out.append(92)
        out.append(c)
    return bytes(out)
"""
OF_TEXT = {
    "T": "str",
    "empty": '""',
    "Match": "ReMatch",
    "Pattern": "RePattern",
    "re": "ttw__re",
    "scan": "ttw__native_rx_scan",
    "spelled": "ttw__native_rx_text(self.ttw__pid, 0, 0)",
    "names": NAMES,
}
OF_BYTES = {
    "T": "bytes",
    "empty": 'b""',
    "Match": "ReBytesMatch",
    "Pattern": "ReBytesPattern",
    "re": "ttw__reb",
    "scan": "ttw__native_rx_scan_bytes",
    "spelled": "ttw__native_rx_bytes(self.ttw__pid)",
    "names": NAMES_OF_BYTES,
}


def matching_source(more: str = "") -> str:
    return Template(MATCHING).substitute({**OF_TEXT, "names": NAMES + more}) + ESCAPE


def pattern_source() -> str:
    return Template(PATTERN).substitute(OF_TEXT)


def bytes_source() -> str:
    return Template(MATCHING + PATTERN).substitute(OF_BYTES) + METHODS_OF_BYTES


def findall_source(count: int, of_bytes: bool) -> str:
    given = OF_BYTES if of_bytes else OF_TEXT
    text = given["T"]
    row = f"tuple[{', '.join([text] * count)}]"
    parts = ", ".join(f"{text}(parts[{k}])" for k in range(count))
    return Template(ROWS).substitute(given, count=str(count), row=row, parts=parts)
