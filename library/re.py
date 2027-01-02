from collections.abc import Callable, Iterator
from enum import Flag
from typing import Self

from typethon import Raw, inout

from _cells import Cell, cell
from _regex_code import Program
from _regex_run import Machine, add_part, letters_in
from _regex_tree import PatternError, Template, parse_template

__all__ = [
    "A",
    "ASCII",
    "DOTALL",
    "I",
    "IGNORECASE",
    "M",
    "MULTILINE",
    "Match",
    "NOFLAG",
    "Pattern",
    "PatternError",
    "RegexFlag",
    "S",
    "U",
    "UNICODE",
    "VERBOSE",
    "X",
    "compile",
    "error",
    "escape",
    "findall",
    "finditer",
    "fullmatch",
    "match",
    "purge",
    "search",
    "split",
    "sub",
    "subn",
]
__lacks__ = {
    "DEBUG": "it prints how CPython compiled the pattern; typethon compiles it in another way",
    "L": "a program of typethon has no locale of its own; write `re.ASCII`",
    "LOCALE": "a program of typethon has no locale of its own; write `re.ASCII`",
    "Scanner": "join the patterns as named groups, `(?P<number>[0-9]+)|(?P<name>[a-z]+)`, and read `m.lastgroup`",
    "template": "CPython removed it",
}

MOST_KEPT = 512
BYTES = 1 << 20
SPECIAL = "()[]{}?*+-|^$\\.&~# \t\n\r\v\f"


class RegexFlag(Flag):
    IGNORECASE = 2
    MULTILINE = 8
    DOTALL = 16
    UNICODE = 32
    VERBOSE = 64
    ASCII = 256

    def __repr__(self) -> str:
        return "re." + (self.name or "NOFLAG").replace("|", "|re.")

    def __str__(self) -> str:
        return repr(self)


error = PatternError
NOFLAG = RegexFlag(0)
I = IGNORECASE = RegexFlag.IGNORECASE
M = MULTILINE = RegexFlag.MULTILINE
S = DOTALL = RegexFlag.DOTALL
U = UNICODE = RegexFlag.UNICODE
X = VERBOSE = RegexFlag.VERBOSE
A = ASCII = RegexFlag.ASCII

kept: dict[tuple[str, int], Cell[Program]] = {}


def letter_byte(text: str, letter: int) -> int: ...


def held_of[T: (str, bytes)](text: T) -> str:
    if isinstance(text, str):
        return text
    else:
        return text.held


def part_of[T: (str, bytes)](text: T, start: int, stop: int) -> T:
    if isinstance(text, str):
        return byte_cut(text, start, stop)
    else:
        return bytes(bytes_cut(text.held, start, stop - start, 1))


class Groups[T: (str, bytes)]:
    def __init__(self, source: T, spans: Raw[int], first: int, count: int) -> None:
        self.source: T = source
        self.spans: Raw[int] = spans
        self.count: int = count
        self.first: int = first
        self.at: int = 0

    def text(self) -> T:
        start = raw_at(self.spans, self.first + 2 * self.at)
        if start < 0 and self.first > 2:
            raise ValueError(f"group {self.at + 1} took no part in the match; write `str | None` for it")
        return part_of(self.source, max(start, 0), max(raw_at(self.spans, self.first + 2 * self.at + 1), 0))

    def sees(self, kind: str) -> bool:
        return (kind == "NoneType") == (raw_at(self.spans, self.first + 2 * self.at) < 0 and self.first > 2)

    def take_none(self) -> None:
        pass

    def take_str(self) -> T:
        return self.text()

    def take_bytes(self) -> T:
        return self.text()

    def take_tuple[P](self: inout[Self]) -> tuple[P, ...]:
        rows: list[P] = []
        for at in range(self.count):
            self.at = at
            rows.append(raw_take_as(self, rows))
        return tuple(rows)

    def take_part(self: inout[Self], at: int) -> None:
        if at >= self.count:
            raise TypeError(f"a tuple of more than {at} texts cannot hold the {self.count} groups of this pattern")
        self.at = at

    def take_parts_end(self) -> None:
        if self.at + 1 < self.count:
            raise TypeError(f"a tuple of {self.at + 1} texts cannot hold the {self.count} groups of this pattern")


def made_of[T: (str, bytes)](like: T, maker: inout[TextMaker]) -> T:
    if isinstance(like, str):
        return maker.done()
    else:
        return bytes(maker.done())


def flag_bits_of(flags: RegexFlag | int) -> int:
    return flags if isinstance(flags, int) else flags.value


def program_of[T: (str, bytes)](pattern: T, flags: int) -> Cell[Program]:
    global kept
    key = (held_of(pattern), flags if isinstance(pattern, str) else flags | BYTES)
    known = kept.get(key)
    if known is not None:
        return known
    made = cell(Program(pattern, flags))
    if len(kept) >= MOST_KEPT:
        kept.clear()
    kept[key] = made
    return made


@handle
class Pattern[T: (str, bytes)]:
    def __init__(self, pattern: T, flags: int) -> None:
        self.source: T = pattern
        self.cell: Cell[Program] = program_of(pattern, flags)

    @property
    def pattern(self) -> T:
        return self.source

    @property
    def flags(self) -> int:
        return raw_at(self.cell.spot, 0).flags

    @property
    def groups(self) -> int:
        return len(raw_at(self.cell.spot, 0).names) - 1

    @property
    def groupindex(self) -> dict[str, int]:
        return {name: at for at, name in enumerate(raw_at(self.cell.spot, 0).names) if name != ""}

    @inner
    def found(self, string: T, pos: int, endpos: int, how: int) -> Match[T] | None:
        text = held_of(string)
        start = placed(string, pos)
        size = placed(string, endpos)
        if start > size:
            return None
        machine = Machine(self.cell, text, size)
        is_found = machine.search(start, False) if how == 0 else machine.tried(start, False, how == 2)
        return Match(self, string, machine.taken(start, size)) if is_found else None

    def search(self, string: T, pos: int = 0, endpos: int = 9223372036854775807) -> Match[T] | None:
        return self.found(string, pos, endpos, 0)

    def match(self, string: T, pos: int = 0, endpos: int = 9223372036854775807) -> Match[T] | None:
        return self.found(string, pos, endpos, 1)

    def fullmatch(self, string: T, pos: int = 0, endpos: int = 9223372036854775807) -> Match[T] | None:
        return self.found(string, pos, endpos, 2)

    def finditer(self, string: T, pos: int = 0, endpos: int = 9223372036854775807) -> Iterator[Match[T]]:
        start = placed(string, pos)
        size = placed(string, endpos)
        machine = Machine(self.cell, held_of(string), size)
        at = start
        must = False
        while at <= size and machine.search(at, must):
            at = raw_at(machine.slots, 1)
            must = at == raw_at(machine.slots, 0)
            yield Match(self, string, machine.taken(start, size))

    def findall(self, string: T, pos: int = 0, endpos: int = 9223372036854775807) -> list[T]:
        groups = self.groups
        if groups > 1:
            raise TypeError("findall() of a pattern with several groups gives tuples; loop over finditer()")
        at = placed(string, pos)
        size = placed(string, endpos)
        machine = Machine(self.cell, held_of(string), size)
        made: list[T] = []
        must = False
        while at <= size and machine.search(at, must):
            at = raw_at(machine.slots, 1)
            must = at == raw_at(machine.slots, 0)
            first = raw_at(machine.slots, 2 * groups)
            last = raw_at(machine.slots, 2 * groups + 1)
            made.append(part_of(string, max(first, 0), max(last, 0)))
        return made

    def findall__typed[G: tuple[T, ...]](self, string: T, pos: int, endpos: int) -> list[G]:
        count = self.groups
        if count < 2:
            raise TypeError("findall() gives tuples only for a pattern with two groups or more")
        at = placed(string, pos)
        size = placed(string, endpos)
        machine = Machine(self.cell, held_of(string), size)
        made: list[G] = []
        must = False
        while at <= size and machine.search(at, must):
            at = raw_at(machine.slots, 1)
            must = at == raw_at(machine.slots, 0)
            groups = Groups(string, machine.slots, 2, count)
            made.append(raw_take_as(groups, made))
        return made

    @inner
    def pieces[G](self, string: T, maxsplit: int, lacked: Callable[[], G]) -> list[G]:
        text = held_of(string)
        size = raw_text_bytes(text)
        machine = Machine(self.cell, text, size)
        made: list[G] = []
        if maxsplit < 0:
            return [string]
        at = 0
        done = 0
        last = 0
        must = False
        while (maxsplit == 0 or done < maxsplit) and machine.search(at, must):
            start = raw_at(machine.slots, 0)
            at = raw_at(machine.slots, 1)
            must = at == start
            made.append(part_of(string, last, start))
            for group in range(1, self.groups + 1):
                first = raw_at(machine.slots, 2 * group)
                if first < 0:
                    made.append(lacked())
                else:
                    made.append(part_of(string, first, raw_at(machine.slots, 2 * group + 1)))
            last = at
            done += 1
        made.append(part_of(string, last, size))
        return made

    def split(self, string: T, maxsplit: int = 0) -> list[T]:
        def lacked() -> T:
            raise TypeError("split() gives None for a group that took no part; write `list[str | None]` for its result")

        return self.pieces(string, maxsplit, lacked)

    def split__typed[G: T | None](self, string: T, maxsplit: int) -> list[G]:
        def lacked() -> G:
            return None

        return self.pieces(string, maxsplit, lacked)

    def sub(self, repl: T | Callable[[Match[T]], T], string: T, count: int = 0) -> T:
        return self.subn(repl, string, count)[0]

    def subn(self, repl: T | Callable[[Match[T]], T], string: T, count: int = 0) -> tuple[T, int]:
        text = held_of(string)
        size = raw_text_bytes(text)
        machine = Machine(self.cell, text, size)
        maker = TextMaker()
        template = Template()
        if isinstance(repl, (str, bytes)):
            template = parse_template(repl, raw_at(self.cell.spot, 0).names)
        at = 0
        done = 0
        last = 0
        must = False
        while (count == 0 or done < count) and machine.search(at, must):
            start = raw_at(machine.slots, 0)
            at = raw_at(machine.slots, 1)
            must = at == start
            add_part(maker, text, last, start)
            if isinstance(repl, (str, bytes)):
                machine.fill(template, maker)
            else:
                maker.add(held_of(repl(Match(self, string, machine.taken(0, size)))))
            last = at
            done += 1
        if done == 0:
            return string, 0
        add_part(maker, text, last, size)
        return made_of(string, maker), done

    def __eq__(self, other: "Pattern[T]") -> bool:
        return self.source == other.source and self.flags == other.flags

    def __hash__(self) -> int:
        return hash((self.source, self.flags))

    def __repr__(self) -> str:
        shown = f"{self.source!r:.200}"
        flags = self.flags
        if isinstance(self.source, str) and flags & 352 == 32:
            flags &= ~32
        names = [f"re.{one.name}" for one in RegexFlag if one.value & flags != 0]
        return f"re.compile({shown}, {'|'.join(names)})" if names else f"re.compile({shown})"


def placed[T: (str, bytes)](string: T, at: int) -> int:
    text = held_of(string)
    size = raw_text_bytes(text)
    if at <= 0:
        return 0
    if at >= size:
        return size
    if isinstance(string, str):
        return letter_byte(text, at)
    return at


@handle
class Match[T: (str, bytes)]:
    def __init__(self, pattern: Pattern[T], string: T, spans: Raw[int]) -> None:
        self.made: Pattern[T] = pattern
        self.source: T = string
        self.spans: Raw[int] = spans

    def __share__(self) -> Match[T]:
        raw_put(self.spans, 0, raw_at(self.spans, 0) + 1)
        return Match(self.made, self.source, self.spans)

    def __del__(self: inout[Self]) -> None:
        left = raw_at(self.spans, 0) - 1
        raw_put(self.spans, 0, left)
        if left == 0:
            raw_free(self.spans)

    @property
    def re(self) -> Pattern[T]:
        return self.made

    @property
    def string(self) -> T:
        return self.source

    @inner
    def place(self, byte: int) -> int:
        if byte <= 0:
            return byte
        string = self.source
        if isinstance(string, str):
            return letters_in(string, 0, byte)
        return byte

    @property
    def pos(self) -> int:
        return self.place(raw_at(self.spans, 1))

    @property
    def endpos(self) -> int:
        return self.place(raw_at(self.spans, 2))

    @property
    def lastindex(self) -> int | None:
        last = raw_at(self.spans, 3)
        return last if last > 0 else None

    @property
    def lastgroup(self) -> str | None:
        last = raw_at(self.spans, 3)
        name = raw_at(self.made.cell.spot, 0).names[max(last, 0)]
        return name if name != "" else None

    @inner
    def group_at(self, key: int | str) -> int:
        names = raw_at(self.made.cell.spot, 0).names
        if isinstance(key, int):
            if 0 <= key < len(names):
                return 4 + 2 * key
        elif key != "" and key in names:
            return 4 + 2 * names.index(key)
        raise IndexError("no such group")

    @inner
    def text_at(self, at: int) -> T | None:
        start = raw_at(self.spans, at)
        if start < 0:
            return None
        return part_of(self.source, start, raw_at(self.spans, at + 1))

    @raises_for("group")
    def __getitem__(self, key: int | str) -> T:
        at = self.group_at(key)
        if raw_at(self.spans, at) < 0:
            raise ValueError(f"group {key!r} took no part in the match; m.group({key!r}) gives None for it")
        return part_of(self.source, raw_at(self.spans, at), raw_at(self.spans, at + 1))

    def group__0(self) -> T:
        return part_of(self.source, raw_at(self.spans, 4), raw_at(self.spans, 5))

    def group__1(self, key: int | str) -> T | None:
        return self.text_at(self.group_at(key))

    def group(self, *keys: int | str) -> tuple[T | None, ...]:
        return tuple([self.text_at(self.group_at(key)) for key in keys])

    def groups__0(self) -> tuple[T | None, ...]:
        return tuple([self.text_at(4 + 2 * group) for group in range(1, self.made.groups + 1)])

    def groups__0__typed[G: tuple[T | None, ...]](self) -> G:
        rows: list[G] = []
        groups = Groups(self.source, self.spans, 6, self.made.groups)
        rows.append(raw_take_as(groups, rows))
        return rows.pop()

    def groups(self, default: T) -> tuple[T, ...]:
        made: list[T] = []
        for group in range(1, self.made.groups + 1):
            text = self.text_at(4 + 2 * group)
            made.append(default if text is None else text)
        return tuple(made)

    def groupdict__0(self) -> dict[str, T | None]:
        return {name: self.text_at(4 + 2 * group) for name, group in self.made.groupindex.items()}

    def groupdict(self, default: T) -> dict[str, T]:
        made: dict[str, T] = {}
        for name, group in self.made.groupindex.items():
            text = self.text_at(4 + 2 * group)
            made[name] = default if text is None else text
        return made

    def start(self, group: int | str = 0) -> int:
        return self.place(raw_at(self.spans, self.group_at(group)))

    def end(self, group: int | str = 0) -> int:
        return self.place(raw_at(self.spans, self.group_at(group) + 1))

    def span(self, group: int | str = 0) -> tuple[int, int]:
        return self.start(group), self.end(group)

    def expand(self, template: T) -> T:
        maker = TextMaker()
        parts = parse_template(template, raw_at(self.made.cell.spot, 0).names)
        maker.add(parts.texts[0])
        for at, group in enumerate(parts.groups):
            start = raw_at(self.spans, 4 + 2 * group)
            if start >= 0:
                add_part(maker, held_of(self.source), start, raw_at(self.spans, 5 + 2 * group))
            maker.add(parts.texts[at + 1])
        return made_of(template, maker)

    def __repr__(self) -> str:
        return f"<re.Match object; span={self.span()}, match={self[0]!r:.50}>"


def compiled[T: (str, bytes)](pattern: T | Pattern[T], flags: RegexFlag | int) -> Pattern[T]:
    if isinstance(pattern, Pattern):
        if flag_bits_of(flags) != 0:
            raise ValueError("cannot process flags argument with a compiled pattern")
        return pattern
    return Pattern(pattern, flag_bits_of(flags))


def compile[T: (str, bytes)](pattern: T | Pattern[T], flags: RegexFlag | int = 0) -> Pattern[T]:  # noqa: A001
    return compiled(pattern, flags)


def search[T: (str, bytes)](pattern: T | Pattern[T], string: T, flags: RegexFlag | int = 0) -> Match[T] | None:
    return compiled(pattern, flags).search(string)


def match[T: (str, bytes)](pattern: T | Pattern[T], string: T, flags: RegexFlag | int = 0) -> Match[T] | None:
    return compiled(pattern, flags).match(string)


def fullmatch[T: (str, bytes)](pattern: T | Pattern[T], string: T, flags: RegexFlag | int = 0) -> Match[T] | None:
    return compiled(pattern, flags).fullmatch(string)


def finditer[T: (str, bytes)](pattern: T | Pattern[T], string: T, flags: RegexFlag | int = 0) -> Generator[Match[T], None]:
    return compiled(pattern, flags).finditer(string)


def findall[T: (str, bytes)](pattern: T | Pattern[T], string: T, flags: RegexFlag | int = 0) -> list[T]:
    return compiled(pattern, flags).findall(string)


def findall__typed[T: (str, bytes), G: tuple[T, ...]](
    pattern: T | Pattern[T], string: T, flags: RegexFlag | int
) -> list[G]:
    made: list[G] = compiled(pattern, flags).findall(string)
    return made


def split[T: (str, bytes)](
    pattern: T | Pattern[T], string: T, maxsplit: int = 0, flags: RegexFlag | int = 0
) -> list[T]:
    return compiled(pattern, flags).split(string, maxsplit)


def split__typed[T: (str, bytes), G: T | None](
    pattern: T | Pattern[T], string: T, maxsplit: int, flags: RegexFlag | int
) -> list[G]:
    made: list[G] = compiled(pattern, flags).split(string, maxsplit)
    return made


def sub[T: (str, bytes)](
    pattern: T | Pattern[T],
    repl: T | Callable[[Match[T]], T],
    string: T,
    count: int = 0,
    flags: RegexFlag | int = 0,
) -> T:
    return compiled(pattern, flags).sub(repl, string, count)


def subn[T: (str, bytes)](
    pattern: T | Pattern[T],
    repl: T | Callable[[Match[T]], T],
    string: T,
    count: int = 0,
    flags: RegexFlag | int = 0,
) -> tuple[T, int]:
    return compiled(pattern, flags).subn(repl, string, count)


def escape[T: (str, bytes)](pattern: T) -> T:
    text = held_of(pattern)
    maker = TextMaker()
    last = 0
    for at in range(raw_text_bytes(text)):
        byte = raw_text_byte(text, at)
        if byte < 128 and chr(byte) in SPECIAL:
            add_part(maker, text, last, at)
            maker.add_byte(92)
            last = at
    add_part(maker, text, last, raw_text_bytes(text))
    return made_of(pattern, maker)


def purge() -> None:
    global kept
    kept.clear()
