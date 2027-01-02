from typing import NamedTuple, Self

from typethon import inout

from _regex_tree import (
    ASCII,
    DOTALL,
    IGNORECASE,
    MULTILINE,
    UNICODE,
    Node,
    PatternError,
    parse_pattern,
)

__all__ = [
    "AGAIN",
    "AGAIN_LAZY",
    "ALL",
    "ANY",
    "AT",
    "ATOMIC",
    "BEGIN",
    "BITS",
    "BOUNDARY",
    "BOUNDARY_ASCII",
    "END",
    "END_LINE",
    "IF",
    "INSIDE",
    "INSIDE_ASCII",
    "ITEMS",
    "JUMP",
    "LEAVE",
    "LINE_BEGIN",
    "LOOK",
    "LOOP",
    "MARK",
    "MATCH",
    "NEVER",
    "REF",
    "RUN",
    "RUN_ALL",
    "RUN_LAZY",
    "SEEN",
    "SET",
    "SPLIT",
    "TEXT",
    "Program",
    "in_category",
    "letter_lower",
]

MATCH = 0
TEXT = 1
ANY = 2
ALL = 3
SET = 4
SPLIT = 5
JUMP = 6
AT = 7
MARK = 8
LOOP = 9
AGAIN = 10
AGAIN_LAZY = 11
RUN = 12
RUN_LAZY = 13
RUN_ALL = 14
REF = 15
IF = 16
LOOK = 17
ATOMIC = 18
LEAVE = 19
NEVER = 20
SEEN = 21

BEGIN = 0
END = 1
END_LINE = 2
LINE_BEGIN = 3
LINE_END = 4
BOUNDARY = 5
INSIDE = 6
BOUNDARY_ASCII = 7
INSIDE_ASCII = 8

BITS = 3
ITEMS = 11
HEAD = 4
STARTS = 4
CASED = 126976
ALONE = -1

TYPE_FLAGS = ASCII | UNICODE
MOST_WORDS = 2000000
MOST_STATES = 2147483647


def letter_other(letter: int, at: int) -> int: ...


def letter_lower(letter: int) -> int: ...


def letter_is(letter: int, how: int) -> bool: ...


def in_category(category: int, letter: int, is_ascii: bool) -> bool:
    how = category >> 1
    found = False
    if letter >= 128:
        found = not is_ascii and letter_is(letter, how)
    elif how == 0:
        found = 48 <= letter <= 57
    elif how == 1:
        found = letter == 32 or 9 <= letter <= 13 or 28 <= letter <= 31 and not is_ascii
    else:
        found = 48 <= letter <= 57 or 97 <= letter | 32 <= 122 or letter == 95
    return found != (category & 1 == 1)


def others(letter: int, is_ascii: bool) -> list[int]:
    if letter < 128 and (is_ascii or letter not in (73, 75, 83, 105, 107, 115)):
        return [letter ^ 32] if 97 <= letter | 32 <= 122 else []
    made: list[int] = []
    if is_ascii:
        return made
    while True:
        other = letter_other(letter, len(made))
        if other < 0:
            return made
        made.append(other)


class Follow:
    def __init__(self) -> None:
        self.bits: list[int] = [0, 0, 0, 0, 0, 0, 0, 0]

    def add(self: inout[Self], byte: int) -> None:
        self.bits[byte >> 5] |= 1 << (byte & 31)

    def holds(self, byte: int) -> bool:
        return self.bits[byte >> 5] >> (byte & 31) & 1 == 1

    def add_all(self: inout[Self]) -> None:
        for at in range(8):
            self.bits[at] = 4294967295

    def join(self: inout[Self], other: "Follow") -> None:
        for at in range(8):
            self.bits[at] |= other.bits[at]

    def meets(self, other: "Follow") -> bool:
        return any(self.bits[at] & other.bits[at] != 0 for at in range(8))


class Setup(NamedTuple):
    is_text: bool
    is_linear: bool


class Coder:
    def __init__(self, setup: Setup) -> None:
        self.is_text: bool = setup.is_text
        self.is_linear: bool = setup.is_linear
        self.code: list[int] = []
        self.loops: int = 0
        self.around: list[tuple[int, int, int]] = []
        self.states: int = 0
        self.is_tied: bool = False
        self.is_start: bool = False

    def emit(self: inout[Self], words: list[int]) -> int:
        at = len(self.code)
        self.code.extend(words)
        if len(self.code) > MOST_WORDS:
            raise PatternError("the pattern is too large")
        return at

    def items_of(self, node: Node, flags: int) -> list[tuple[int, int, int]]:
        is_ascii = flags & ASCII != 0
        made: list[tuple[int, int, int]] = []
        given = node.items if node.kind == "set" else [(0, node.a, node.a)]
        for kind, low, high in given:
            if kind == 0:
                made.append((0, low, high))
        for kind, low, high in given:
            if kind == 1:
                made.append((1, low, 1 if is_ascii else 0))
                continue
            if flags & IGNORECASE == 0:
                continue
            for letter in range(low, min(high + 1, CASED)):
                for other in others(letter, is_ascii):
                    if not any(kind == 0 and least <= other <= most for kind, least, most in made):
                        made.append((0, other, other))
        return made

    def matches(self, node: Node, items: list[tuple[int, int, int]], letter: int, flags: int) -> bool:
        if node.kind == "any":
            return letter != 10 or flags & DOTALL != 0
        found = False
        for kind, low, high in items:
            found = found or (low <= letter <= high if kind == 0 else in_category(low, letter, high == 1))
        return found != (node.kind == "set" and node.a == 1)

    def one(self: inout[Self], node: Node, flags: int) -> None:
        if node.kind == "any":
            self.emit([ALL if flags & DOTALL != 0 else ANY])
            return
        items = self.items_of(node, flags)
        at = self.emit([SET, 1 if node.kind == "set" and node.a == 1 else 0, len(items), 0, 0, 0, 0, 0, 0, 0, 0])
        for letter in range(256):
            if self.matches(node, items, letter, flags):
                self.code[at + BITS + (letter >> 5)] |= 1 << (letter & 31)
        for kind, low, high in items:
            self.emit([kind, low, high])

    def text(self: inout[Self], parts: list[Node], start: int, flags: int) -> int:
        at = start
        made: list[int] = []
        while at < len(parts) and parts[at].kind == "letter" and len(self.items_of(parts[at], flags)) == 1:
            letter = parts[at].a
            if self.is_text:
                made.extend(list(chr(letter).encode("utf-8")))
            else:
                made.append(letter)
            at += 1
        if at > start:
            self.emit([TEXT, len(made)])
            self.emit(made)
        return at

    def first(self, node: Node, flags: int, after: Follow) -> Follow:
        made = Follow()
        if node.kind in ("letter", "set", "any"):
            self.first_bytes(made, node, flags)
        elif node.kind == "all":
            return self.first_from(node.parts, 0, flags, after)
        elif node.kind == "any of":
            for part in node.parts:
                made.join(self.first(part, flags, after))
        elif node.kind in ("group", "atomic"):
            return self.first(node.parts[0], combined(flags, node.b, node.c), after)
        elif node.kind == "repeat":
            made.join(self.first(node.parts[0], flags, after))
            if node.low == 0 or node.a == 0:
                made.join(after)
        elif self.is_start and node.kind in ("begin", "end", "start", "stop", "boundary", "look"):
            made.join(after)
        elif node.kind != "never":
            made.add_all()
        return made

    def first_bytes(self, made: inout[Follow], node: Node, flags: int) -> None:
        items = self.items_of(node, flags)
        if self.is_text and node.kind == "letter" and len(items) == 1:
            made.add(chr(node.a).encode("utf-8")[0])
            return
        for letter in range(128 if self.is_text else 256):
            if self.matches(node, items, letter, flags):
                made.add(letter)
        is_plain = node.kind == "letter" or node.kind == "set" and node.a == 0
        if self.is_text and not (is_plain and all(is_narrow(item) for item in items)):
            for byte in range(194, 245):
                made.add(byte)

    def first_from(self, parts: list[Node], start: int, flags: int, after: Follow) -> Follow:
        made = Follow()
        made.join(after)
        for at in range(len(parts) - 1, start - 1, -1):
            made = self.first(parts[at], flags, made)
        return made

    def remember(self: inout[Self]) -> int:
        at = len(self.code)
        if self.is_linear:
            self.emit([SEEN, self.states, len(self.around)])
            count = 1
            for loop, most, is_empty in self.around:
                self.code.extend([loop, most, is_empty])
                count *= (most + 1) * (1 + is_empty)
                if count > MOST_STATES:
                    count = MOST_STATES
            self.states = min(self.states + count, MOST_STATES)
        return at

    def walk(self: inout[Self], node: Node, flags: int, after: Follow) -> None:
        kind = node.kind
        if kind == "all":
            self.walk_all(node, flags, after)
        elif kind in ("letter", "set", "any"):
            self.one(node, flags)
        elif kind == "group":
            if node.a >= 0:
                self.emit([MARK, 2 * node.a])
            self.walk(node.parts[0], combined(flags, node.b, node.c), after)
            if node.a >= 0:
                self.emit([MARK, 2 * node.a + 1])
        elif kind == "any of":
            self.walk_any(node, flags, after)
        elif kind == "repeat":
            self.walk_repeat(node, flags, after)
        elif kind == "ref":
            self.is_tied = True
            self.emit([REF, node.a, 0 if flags & IGNORECASE == 0 else 1 if flags & ASCII != 0 else 2])
        elif kind == "look":
            self.walk_look(node, flags)
        elif kind == "atomic":
            self.is_tied = True
            self.emit([ATOMIC])
            self.walk(node.parts[0], flags, after)
            self.emit([LEAVE])
        elif kind == "if":
            self.walk_if(node, flags, after)
        elif kind == "never":
            self.emit([NEVER])
        else:
            self.emit([AT, anchor(node, flags)])

    def walk_all(self: inout[Self], node: Node, flags: int, after: Follow) -> None:
        follows: list[Follow] = []
        follow = Follow()
        follow.join(after)
        for at in range(len(node.parts) - 1, -1, -1):
            before = self.first(node.parts[at], flags, follow)
            follows.append(follow)
            follow = before
        follows.reverse()
        at = 0
        while at < len(node.parts):
            after_text = self.text(node.parts, at, flags)
            if after_text > at:
                at = after_text
                continue
            self.walk(node.parts[at], flags, follows[at])
            at += 1

    def walk_any(self: inout[Self], node: Node, flags: int, after: Follow) -> None:
        jumps: list[int] = []
        self.remember()
        last = len(node.parts) - 1
        for at, part in enumerate(node.parts):
            split = -1
            if at < last:
                split = self.emit([SPLIT, 0, 0])
            self.walk(part, flags, after)
            if split >= 0:
                jumps.append(self.emit([JUMP, 0]))
                self.code[split + 1] = split + 3
                self.code[split + 2] = len(self.code)
        for jump in jumps:
            self.code[jump + 1] = len(self.code)

    def walk_repeat(self: inout[Self], node: Node, flags: int, after: Follow) -> None:
        low, high, how = node.a, node.b, node.c
        body = node.parts[0]
        if how == 2:
            self.is_tied = True
            self.emit([ATOMIC])
        follow = self.first(body, flags, after)
        follow.join(after)
        if not self.is_linear and body.kind in ("letter", "set", "any"):
            is_sure = how == 2 or how == 0 and not self.first(body, flags, after).meets(after)
            at = self.emit([RUN_LAZY if how == 1 else RUN_ALL if is_sure else RUN, low, high, 0])
            self.one(body, flags)
            self.code[at + 3] = len(self.code)
        else:
            loop = self.loops
            self.loops += 1
            start = self.emit([LOOP, loop, low, high, 0])
            self.around.append((loop, low if high < 0 else high, 1 if body.low == 0 else 0))
            self.walk(body, flags, follow)
            self.code[start + 4] = self.remember()
            self.around.pop()
            self.emit([AGAIN_LAZY if how == 1 else AGAIN, loop, low, high, start + 5])
        if how == 2:
            self.emit([LEAVE])

    def walk_look(self: inout[Self], node: Node, flags: int) -> None:
        self.is_tied = True
        body = node.parts[0]
        behind = 0
        if node.a == 1:
            if body.low != body.high:
                raise PatternError("look-behind requires fixed-width pattern")
            behind = body.low
        at = self.emit([LOOK, node.b, behind, 0])
        anything = Follow()
        anything.add_all()
        self.walk(body, flags, anything)
        self.emit([LEAVE])
        self.code[at + 3] = len(self.code)

    def walk_if(self: inout[Self], node: Node, flags: int, after: Follow) -> None:
        self.is_tied = True
        at = self.emit([IF, node.a, 0])
        self.walk(node.parts[0], flags, after)
        if len(node.parts) == 1:
            self.code[at + 2] = len(self.code)
            return
        jump = self.emit([JUMP, 0])
        self.code[at + 2] = len(self.code)
        self.walk(node.parts[1], flags, after)
        self.code[jump + 1] = len(self.code)


def is_narrow(item: tuple[int, int, int]) -> bool:
    kind, _, high = item
    return high < 128 if kind == 0 else high == 1 and item[1] & 1 == 0


def combined(flags: int, added: int, removed: int) -> int:
    if added & TYPE_FLAGS != 0:
        flags &= ~TYPE_FLAGS
    return (flags | added) & ~removed


def anchor(node: Node, flags: int) -> int:
    if node.kind == "begin":
        return BEGIN
    if node.kind == "end":
        return END
    if node.kind == "start":
        return LINE_BEGIN if flags & MULTILINE != 0 else BEGIN
    if node.kind == "stop":
        return LINE_END if flags & MULTILINE != 0 else END_LINE
    return (BOUNDARY_ASCII if flags & ASCII != 0 else BOUNDARY) + node.a


class Program:
    def __init__(self, source: str | bytes, flags: int) -> None:
        tree, known, names = parse_pattern(source, flags)
        is_text = isinstance(source, str)
        reading = known if is_text else known | ASCII
        coder = Coder(Setup(is_text, False))
        nothing = Follow()
        coder.walk(tree, reading, nothing)
        coder.emit([MATCH])
        self.flags: int = known
        self.names: list[str] = names
        self.is_text: bool = is_text
        self.starts: list[int] = [0, 0, 0, 0, 0, 0, 0, 0]
        self.is_filtered: bool = tree.low > 0
        coder.is_start = True
        if self.is_filtered:
            self.starts = coder.first(tree, reading, nothing).bits
        self.prefix: str = prefix_of(coder.code)
        self.is_first: bool = is_first(coder.code)
        self.loops: int = coder.loops
        self.code: list[int] = []
        self.linear: list[int] = []
        self.states: int = 0
        self.linear_loops: int = 0
        if not coder.is_tied:
            other = Coder(Setup(is_text, True))
            other.walk(tree, reading, nothing)
            other.emit([MATCH])
            if 0 < other.states < MOST_STATES:
                self.states = other.states
                self.linear_loops = other.loops
                self.linear = other.code
        self.code = coder.code


def is_first(code: list[int]) -> bool:
    at = 0
    while code[at] == MARK:
        at += 2
    return code[at] == AT and code[at + 1] == BEGIN


def prefix_of(code: list[int]) -> str:
    at = 0
    while code[at] == MARK:
        at += 2
    if code[at] != TEXT:
        return ""
    made = TextMaker()
    for k in range(code[at + 1]):
        made.add_byte(code[at + 2 + k])
    return made.whole()
