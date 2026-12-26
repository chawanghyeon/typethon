from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from typing import Final, Generic, NamedTuple, Self, TypeVar

from typethon import inout, own

T = TypeVar("T")

PYTHON: Final = 311
WINDOW: Final = 10


class Match(NamedTuple):
    a: int
    b: int
    size: int


def calculate_ratio(matches: int, length: int) -> float:
    if length > 0:
        return 2.0 * matches / length
    return 1.0


def joined_blocks(found: list[tuple[int, int, int]], la: int, lb: int) -> list[Match]:
    out: list[Match] = []
    i1, j1, k1 = 0, 0, 0
    for i2, j2, k2 in found:
        if i1 + k1 == i2 and j1 + k1 == j2:
            k1 += k2
            continue
        if k1 > 0:
            out.append(Match(i1, j1, k1))
        i1, j1, k1 = i2, j2, k2
    if k1 > 0:
        out.append(Match(i1, j1, k1))
    out.append(Match(la, lb, 0))
    return out


class SequenceMatcher(Generic[T]):
    def __init__(self, isjunk: Callable[[T], bool] | None = None, *, autojunk: bool = True) -> None:
        self.isjunk: Callable[[T], bool] | None = isjunk
        self.autojunk: bool = autojunk
        self.ttw__first: list[T] = []
        self.ttw__second: list[T] = []
        self.b2j: dict[T, list[int]] = {}
        self.bjunk: set[T] = set()
        self.bpopular: set[T] = set()
        self.fullbcount: dict[T, int] = {}
        self.ttw__counted: bool = False
        self.matching_blocks: list[Match] | None = None
        self.opcodes: list[tuple[str, int, int, int, int]] | None = None

    def set_seqs(self: inout[Self], a: Iterable[T], b: Iterable[T]) -> None:
        self.ttw__put_first([x for x in a])
        self.ttw__put_second([x for x in b])

    def set_seq1(self: inout[Self], a: Iterable[T]) -> None:
        self.ttw__put_first([x for x in a])

    def set_seq2(self: inout[Self], b: Iterable[T]) -> None:
        self.ttw__put_second([x for x in b])

    def ttw__put_first(self: inout[Self], a: own[list[T]]) -> None:
        self.ttw__first = a
        self.matching_blocks = None
        self.opcodes = None

    def ttw__put_second(self: inout[Self], b: own[list[T]]) -> None:
        self.ttw__second = b
        self.matching_blocks = None
        self.opcodes = None
        self.ttw__counted = False
        self.ttw__chain_b()

    def ttw__chain_b(self: inout[Self]) -> None:
        b2j: dict[T, list[int]] = {}
        for i in range(len(self.ttw__second)):
            elt = self.ttw__second[i]
            if elt not in b2j:
                b2j[elt] = []
            b2j[elt].append(i)
        junk: set[T] = set()
        isjunk = self.isjunk
        if isjunk is not None:
            for elt in b2j:
                if isjunk(elt):
                    junk.add(elt)
        for elt in junk:
            del b2j[elt]
        n = len(self.ttw__second)
        most = n // 100 + 1 if self.autojunk and n >= 200 else n
        popular = {elt for elt, idxs in b2j.items() if len(idxs) > most}
        for elt in popular:
            del b2j[elt]
        self.b2j = b2j
        self.bjunk = junk
        self.bpopular = popular

    def ttw__longest(self, alo: int, ahi: int, blo: int, bhi: int) -> tuple[int, int, int]:
        besti, bestj, bestsize = alo, blo, 0
        sizes: dict[int, int] = {}
        for i in range(alo, ahi):
            fresh: dict[int, int] = {}
            if self.ttw__first[i] in self.b2j:
                for j in self.b2j[self.ttw__first[i]]:
                    if j < blo:
                        continue
                    if j >= bhi:
                        break
                    k = sizes.get(j - 1, 0) + 1
                    fresh[j] = k
                    if k > bestsize:
                        besti, bestj, bestsize = i - k + 1, j - k + 1, k
            sizes = fresh
        return besti, bestj, bestsize

    def ttw__pairs(self, i: int, j: int, junk: bool) -> bool:
        return (self.ttw__second[j] in self.bjunk) == junk and self.ttw__first[i] == self.ttw__second[j]

    def find_longest_match(self, alo: int = 0, ahi: int | None = None, blo: int = 0, bhi: int | None = None) -> Match:
        end = len(self.ttw__first) if ahi is None else ahi
        stop = len(self.ttw__second) if bhi is None else bhi
        i, j, size = self.ttw__longest(alo, end, blo, stop)
        for junk in (False, True):
            while i > alo and j > blo and self.ttw__pairs(i - 1, j - 1, junk):
                i, j, size = i - 1, j - 1, size + 1
            while i + size < end and j + size < stop and self.ttw__pairs(i + size, j + size, junk):
                size += 1
        return Match(i, j, size)

    def ttw__find_blocks(self) -> list[Match]:
        la, lb = len(self.ttw__first), len(self.ttw__second)
        queue = [(0, la, 0, lb)]
        found: list[tuple[int, int, int]] = []
        while len(queue) > 0:
            alo, ahi, blo, bhi = queue.pop()
            i, j, k = self.find_longest_match(alo, ahi, blo, bhi)
            if k > 0:
                found.append((i, j, k))
                if alo < i and blo < j:
                    queue.append((alo, i, blo, j))
                if i + k < ahi and j + k < bhi:
                    queue.append((i + k, ahi, j + k, bhi))
        found.sort()
        return joined_blocks(found, la, lb)

    def get_matching_blocks(self: inout[Self]) -> list[Match]:
        known = self.matching_blocks
        if known is not None:
            return [block for block in known]
        made = self.ttw__find_blocks()
        self.matching_blocks = [block for block in made]
        return made

    def ttw__find_opcodes(self: inout[Self]) -> list[tuple[str, int, int, int, int]]:
        answer: list[tuple[str, int, int, int, int]] = []
        i, j = 0, 0
        for ai, bj, size in self.get_matching_blocks():
            if i < ai and j < bj:
                answer.append(("replace", i, ai, j, bj))
            elif i < ai:
                answer.append(("delete", i, ai, j, bj))
            elif j < bj:
                answer.append(("insert", i, ai, j, bj))
            i, j = ai + size, bj + size
            if size > 0:
                answer.append(("equal", ai, i, bj, j))
        return answer

    def get_opcodes(self: inout[Self]) -> list[tuple[str, int, int, int, int]]:
        known = self.opcodes
        if known is not None:
            return [code for code in known]
        made = self.ttw__find_opcodes()
        self.opcodes = [code for code in made]
        return made

    def get_grouped_opcodes(self: inout[Self], n: int = 3) -> Iterator[list[tuple[str, int, int, int, int]]]:
        codes = self.get_opcodes()
        empty = len(codes) == 0
        if empty:
            codes.append(("equal", 0, 1, 0, 1))
        trim_ends(codes, n)
        if not empty:
            self.opcodes = [code for code in codes]
        group: list[tuple[str, int, int, int, int]] = []
        for tag, i1, i2, j1, j2 in codes:
            start, begin = i1, j1
            if tag == "equal" and i2 - i1 > n + n:
                group.append((tag, i1, min(i2, i1 + n), j1, min(j2, j1 + n)))
                yield group
                group = []
                start, begin = max(i1, i2 - n), max(j1, j2 - n)
            group.append((tag, start, i2, begin, j2))
        if len(group) > 1 or group[0][0] != "equal":
            yield group

    def ratio(self: inout[Self]) -> float:
        matches = sum(block.size for block in self.get_matching_blocks())
        return calculate_ratio(matches, len(self.ttw__first) + len(self.ttw__second))

    def ttw__count_second(self: inout[Self]) -> None:
        fullbcount: dict[T, int] = {}
        for elt in self.ttw__second:
            fullbcount[elt] = fullbcount.get(elt, 0) + 1
        self.fullbcount = fullbcount
        self.ttw__counted = True

    def quick_ratio(self: inout[Self]) -> float:
        if not self.ttw__counted:
            self.ttw__count_second()
        avail: dict[T, int] = {}
        matches = 0
        for elt in self.ttw__first:
            numb = avail[elt] if elt in avail else self.fullbcount.get(elt, 0)
            avail[elt] = numb - 1
            if numb > 0:
                matches += 1
        return calculate_ratio(matches, len(self.ttw__first) + len(self.ttw__second))

    def real_quick_ratio(self) -> float:
        la, lb = len(self.ttw__first), len(self.ttw__second)
        return calculate_ratio(min(la, lb), la + lb)


def SequenceMatcher__of(a: Iterable[T], b: Iterable[T], autojunk: bool = True) -> SequenceMatcher[T]:
    made: SequenceMatcher[T] = SequenceMatcher(autojunk=autojunk)
    made.ttw__put_first([x for x in a])
    made.ttw__put_second([x for x in b])
    return made


def SequenceMatcher__junk(
    isjunk: Callable[[T], bool] | None, a: Iterable[T], b: Iterable[T], autojunk: bool = True
) -> SequenceMatcher[T]:
    made: SequenceMatcher[T] = SequenceMatcher(isjunk, autojunk=autojunk)
    made.ttw__put_first([x for x in a])
    made.ttw__put_second([x for x in b])
    return made


def trim_ends(codes: inout[list[tuple[str, int, int, int, int]]], n: int) -> None:
    tag, i1, i2, j1, j2 = codes[0]
    if tag == "equal":
        codes[0] = ("equal", max(i1, i2 - n), i2, max(j1, j2 - n), j2)
    last, i3, i4, j3, j4 = codes[-1]
    if last == "equal":
        codes[-1] = ("equal", i3, min(i4, i3 + n), j3, min(j4, j3 + n))


def closer(cruncher: inout[SequenceMatcher[str]], best: float) -> bool:
    return cruncher.real_quick_ratio() > best and cruncher.quick_ratio() > best and cruncher.ratio() > best


def get_close_matches(word: str, possibilities: Iterable[str], n: int = 3, cutoff: float = 0.6) -> list[str]:
    if not n > 0:
        raise ValueError(f"n must be > 0: {n!r}")
    if not 0.0 <= cutoff <= 1.0:
        raise ValueError(f"cutoff must be in [0.0, 1.0]: {cutoff!r}")
    found: list[tuple[float, str]] = []
    matcher: SequenceMatcher[str] = SequenceMatcher()
    matcher.ttw__put_second([ch for ch in word])
    for x in possibilities:
        matcher.ttw__put_first([ch for ch in x])
        if matcher.real_quick_ratio() >= cutoff and matcher.quick_ratio() >= cutoff and matcher.ratio() >= cutoff:
            found.append((matcher.ratio(), x))
    found.sort(reverse=True)
    return [x for _, x in found[:n]]


def dump(tag: str, lines: list[str], lo: int, hi: int, out: inout[list[str]]) -> None:
    for i in range(lo, hi):
        out.append(f"{tag} {lines[i]}")


def plain_replace(a: list[str], b: list[str], span: tuple[int, int, int, int], out: inout[list[str]]) -> None:
    alo, ahi, blo, bhi = span
    if bhi - blo < ahi - alo:
        dump("+", b, blo, bhi, out)
        dump("-", a, alo, ahi, out)
    else:
        dump("-", a, alo, ahi, out)
        dump("+", b, blo, bhi, out)


def keep_original_ws(s: str, tag_s: str) -> str:
    return "".join([c if tag_c == " " and c.isspace() else tag_c for c, tag_c in zip(s, tag_s, strict=False)])


def tag_marks(tag: str, count: int, alone: str) -> str:
    if tag == "replace":
        return "^" * count
    return " " * count if tag == "equal" else alone * count


def marked(line: str, tags: str, sign: str, out: inout[list[str]]) -> None:
    kept = keep_original_ws(line, tags).rstrip()
    out.append(f"{sign} {line}")
    if kept != "":
        out.append(f"? {kept}\n")


def synch(aelt: str, belt: str, cruncher: inout[SequenceMatcher[str]], out: inout[list[str]]) -> None:
    if aelt == belt:
        out.append("  " + aelt)
        return
    cruncher.ttw__put_first([ch for ch in aelt])
    cruncher.ttw__put_second([ch for ch in belt])
    atags, btags = "", ""
    for tag, ai1, ai2, bj1, bj2 in cruncher.get_opcodes():
        atags += tag_marks(tag, ai2 - ai1, "-")
        btags += tag_marks(tag, bj2 - bj1, "+")
    marked(aelt, atags, "-", out)
    marked(belt, btags, "+", out)


class Differ:
    def __init__(
        self, linejunk: Callable[[str], bool] | None = None, charjunk: Callable[[str], bool] | None = None
    ) -> None:
        self.linejunk: Callable[[str], bool] | None = linejunk
        self.charjunk: Callable[[str], bool] | None = charjunk

    def compare(self, a: Iterable[str], b: Iterable[str]) -> Iterator[str]:
        for line in self.ttw__delta([x for x in a], [x for x in b]):
            yield line

    def ttw__delta(self, a: list[str], b: list[str]) -> list[str]:
        out: list[str] = []
        cruncher: SequenceMatcher[str] = SequenceMatcher(self.linejunk)
        cruncher.ttw__put_first([x for x in a])
        cruncher.ttw__put_second([x for x in b])
        for tag, alo, ahi, blo, bhi in cruncher.get_opcodes():
            if tag == "equal":
                dump(" ", a, alo, ahi, out)
            elif tag == "replace" and PYTHON >= 314:
                self.ttw__windowed_replace(a, b, (alo, ahi, blo, bhi), out)
            else:
                self.ttw__fancy_helper(a, b, (alo, ahi, blo, bhi), out)
        return out

    def ttw__fancy_helper(
        self, a: list[str], b: list[str], span: tuple[int, int, int, int], out: inout[list[str]]
    ) -> None:
        alo, ahi, blo, bhi = span
        if PYTHON < 314 and alo < ahi and blo < bhi:
            self.ttw__fancy_replace(a, b, span, out)
        else:
            plain_replace(a, b, span, out)

    def ttw__fancy_replace(
        self, a: list[str], b: list[str], span: tuple[int, int, int, int], out: inout[list[str]]
    ) -> None:
        alo, ahi, blo, bhi = span
        cruncher: SequenceMatcher[str] = SequenceMatcher(self.charjunk)
        best_ratio, best_i, best_j = 0.74, -1, -1
        eqi, eqj = -1, -1
        for j in range(blo, bhi):
            cruncher.ttw__put_second([ch for ch in b[j]])
            for i in range(alo, ahi):
                if a[i] == b[j]:
                    if eqi < 0:
                        eqi, eqj = i, j
                    continue
                cruncher.ttw__put_first([ch for ch in a[i]])
                if closer(cruncher, best_ratio):
                    best_ratio, best_i, best_j = cruncher.ratio(), i, j
        if best_ratio < 0.75:
            if eqi < 0:
                plain_replace(a, b, span, out)
                return
            best_i, best_j = eqi, eqj
        self.ttw__fancy_helper(a, b, (alo, best_i, blo, best_j), out)
        synch(a[best_i], b[best_j], cruncher, out)
        self.ttw__fancy_helper(a, b, (best_i + 1, ahi, best_j + 1, bhi), out)

    def ttw__windowed_replace(
        self, a: list[str], b: list[str], span: tuple[int, int, int, int], out: inout[list[str]]
    ) -> None:
        alo, ahi, blo, bhi = span
        cruncher: SequenceMatcher[str] = SequenceMatcher(self.charjunk)
        dump_i, dump_j = alo, blo
        for j in range(blo, bhi):
            cruncher.ttw__put_second([ch for ch in b[j]])
            aequiv = alo + (j - blo)
            low, high = max(aequiv - WINDOW, dump_i), min(aequiv + WINDOW + 1, ahi)
            if low >= high:
                break
            best_ratio, best_i = 0.74999, -1
            for i in range(low, high):
                cruncher.ttw__put_first([ch for ch in a[i]])
                if closer(cruncher, best_ratio):
                    best_ratio, best_i = cruncher.ratio(), i
            if best_i < 0:
                continue
            plain_replace(a, b, (dump_i, best_i, dump_j, j), out)
            synch(a[best_i], b[j], cruncher, out)
            dump_i, dump_j = best_i + 1, j + 1
        plain_replace(a, b, (dump_i, ahi, dump_j, bhi), out)


def IS_LINE_JUNK(line: str) -> bool:
    return line.strip() in ("", "#")


def IS_CHARACTER_JUNK(ch: str) -> bool:
    return ch in " \t"


def ndiff(a: Iterable[str], b: Iterable[str], linejunk: Callable[[str], bool] | None = None) -> Iterator[str]:
    made = Differ(linejunk, IS_CHARACTER_JUNK)
    for line in made.ttw__delta([x for x in a], [x for x in b]):
        yield line


def ndiff__charjunk(
    a: Iterable[str],
    b: Iterable[str],
    linejunk: Callable[[str], bool] | None = None,
    charjunk: Callable[[str], bool] | None = None,
) -> Iterator[str]:
    made = Differ(linejunk, charjunk)
    for line in made.ttw__delta([x for x in a], [x for x in b]):
        yield line


def restore(delta: Iterable[str], which: int) -> Iterator[str]:
    if which not in (1, 2):
        raise ValueError(f"unknown delta choice (must be 1 or 2): {which!r}")
    tag = "- " if which == 1 else "+ "
    for line in delta:
        start = line[:2]
        if start == "  " or start == tag:
            yield line[2:]


def grouped(a: list[str], b: list[str], n: int) -> list[list[tuple[str, int, int, int, int]]]:
    matcher: SequenceMatcher[str] = SequenceMatcher()
    matcher.ttw__put_first([x for x in a])
    matcher.ttw__put_second([x for x in b])
    out: list[list[tuple[str, int, int, int, int]]] = []
    for group in matcher.get_grouped_opcodes(n):
        out.append(group)
    return out


def named_file(sign: str, name: str, date: str, lineterm: str) -> str:
    when = f"\t{date}" if date != "" else ""
    return f"{sign} {name}{when}{lineterm}"


def format_range_unified(start: int, stop: int) -> str:
    length = stop - start
    if length == 1:
        return f"{start + 1}"
    return f"{start if length == 0 else start + 1},{length}"


def unified_diff(
    a: Sequence[str],
    b: Sequence[str],
    fromfile: str = "",
    tofile: str = "",
    fromfiledate: str = "",
    tofiledate: str = "",
    n: int = 3,
    lineterm: str = "\n",
) -> Iterator[str]:
    old, new = [x for x in a], [x for x in b]
    started = False
    for group in grouped(old, new, n):
        if not started:
            started = True
            yield named_file("---", fromfile, fromfiledate, lineterm)
            yield named_file("+++", tofile, tofiledate, lineterm)
        first, last = group[0], group[-1]
        file1_range = format_range_unified(first[1], last[2])
        file2_range = format_range_unified(first[3], last[4])
        yield f"@@ -{file1_range} +{file2_range} @@{lineterm}"
        for tag, i1, i2, j1, j2 in group:
            for i in range(i1, i2):
                yield (" " if tag == "equal" else "-") + old[i]
            if tag != "equal":
                for j in range(j1, j2):
                    yield "+" + new[j]


def format_range_context(start: int, stop: int) -> str:
    length = stop - start
    beginning = start if length == 0 else start + 1
    if length <= 1:
        return f"{beginning}"
    return f"{beginning},{beginning + length - 1}"


def changes(group: list[tuple[str, int, int, int, int]], alone: str) -> bool:
    return any(code[0] == "replace" or code[0] == alone for code in group)


def context_prefix(tag: str, alone: str) -> str:
    if tag == "equal":
        return "  "
    return "! " if tag == "replace" else alone


def context_diff(
    a: Sequence[str],
    b: Sequence[str],
    fromfile: str = "",
    tofile: str = "",
    fromfiledate: str = "",
    tofiledate: str = "",
    n: int = 3,
    lineterm: str = "\n",
) -> Iterator[str]:
    old, new = [x for x in a], [x for x in b]
    started = False
    for group in grouped(old, new, n):
        if not started:
            started = True
            yield named_file("***", fromfile, fromfiledate, lineterm)
            yield named_file("---", tofile, tofiledate, lineterm)
        first, last = group[0], group[-1]
        yield "***************" + lineterm
        yield f"*** {format_range_context(first[1], last[2])} ****{lineterm}"
        if changes(group, "delete"):
            for tag, i1, i2, _, _ in group:
                for i in range(i1, i2):
                    yield context_prefix(tag, "- ") + old[i]
        yield f"--- {format_range_context(first[3], last[4])} ----{lineterm}"
        if changes(group, "insert"):
            for tag, _, _, j1, j2 in group:
                for j in range(j1, j2):
                    yield context_prefix(tag, "+ ") + new[j]


__all__ = [
    "IS_CHARACTER_JUNK",
    "IS_LINE_JUNK",
    "Differ",
    "Match",
    "SequenceMatcher",
    "context_diff",
    "get_close_matches",
    "ndiff",
    "restore",
    "unified_diff",
]
