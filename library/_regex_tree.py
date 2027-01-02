from typing import Self

from typethon import inout, own

__all__ = [
    "ASCII",
    "DOTALL",
    "IGNORECASE",
    "LOCALE",
    "MULTILINE",
    "UNICODE",
    "VERBOSE",
    "Node",
    "PatternError",
    "Template",
    "parse_pattern",
    "parse_template",
]

IGNORECASE = 2
LOCALE = 4
MULTILINE = 8
DOTALL = 16
UNICODE = 32
VERBOSE = 64
DEBUG = 128
ASCII = 256
TYPE_FLAGS = ASCII | LOCALE | UNICODE
LETTERS = "iLmsxau"
FLAGS = (IGNORECASE, LOCALE, MULTILINE, DOTALL, VERBOSE, ASCII, UNICODE)

ESCAPED = 1 << 21
MAX_REPEAT = 4294967295
MAX_WIDTH = 1 << 61
MAX_GROUPS = 1073741823


class PatternError(Exception):
    def __init__(self, msg: str, pattern: str | bytes | None = None, pos: int | None = None) -> None:
        self._msg: str = msg
        self._pattern: str | bytes | None = pattern
        self._pos: int | None = pos
        self._lineno: int | None = None
        self._colno: int | None = None
        whole = msg
        if pattern is not None and pos is not None:
            letters = pattern if isinstance(pattern, str) else pattern.decode("latin-1")
            line = letters.count("\n", 0, pos) + 1
            column = pos - letters.rfind("\n", 0, pos)
            self._lineno = line
            self._colno = column
            whole = f"{msg} at position {pos}"
            if "\n" in letters:
                whole = f"{whole} (line {line}, column {column})"
        super().__init__(whole)

    @property
    def msg(self) -> str:
        return self._msg

    @property
    def pattern(self) -> str | bytes | None:
        return self._pattern

    @property
    def pos(self) -> int | None:
        return self._pos

    @property
    def lineno(self) -> int | None:
        return self._lineno

    @property
    def colno(self) -> int | None:
        return self._colno


class Node:
    def __init__(self, kind: str, a: int = 0, b: int = 0, c: int = 0) -> None:
        self.kind: str = kind
        self.a: int = a
        self.b: int = b
        self.c: int = c
        self.items: list[tuple[int, int, int]] = []
        self.parts: list[Node] = []
        self.low: int = 1
        self.high: int = 1


def holding(made: own[Node], low: int, high: int) -> Node:
    made.low = min(low, MAX_WIDTH)
    made.high = min(high, MAX_WIDTH)
    return made


def named(letter: int) -> str:
    return "\\" + chr(letter - ESCAPED) if letter >= ESCAPED else chr(letter)


def is_digit(letter: int) -> bool:
    return 48 <= letter <= 57


def is_octal(letter: int) -> bool:
    return 48 <= letter <= 55


def is_hex(letter: int) -> bool:
    return 48 <= letter <= 57 or 65 <= letter <= 70 or 97 <= letter <= 102


def is_ascii_letter(letter: int) -> bool:
    return 65 <= letter <= 90 or 97 <= letter <= 122


def escape_of(letter: int) -> int:
    at = "abfnrtv\\".find(chr(letter))
    return (7, 8, 12, 10, 13, 9, 11, 92)[at] if at >= 0 else -1


def category_of(letter: int) -> int:
    return "dDsSwW".find(chr(letter))


class Tokens:
    def __init__(self, source: str | bytes) -> None:
        self.source: str | bytes = source
        self.is_text: bool = isinstance(source, str)
        letters = source if isinstance(source, str) else source.decode("latin-1")
        self.points: list[int] = [ord(letter) for letter in letters]
        self.at: int = 0
        self.next: int = -1
        self.step()

    def step(self: inout[Self]) -> None:
        at = self.at
        if at >= len(self.points):
            self.next = -1
            return
        letter = self.points[at]
        if letter == 92:
            at += 1
            if at >= len(self.points):
                raise PatternError("bad escape (end of pattern)", self.source, len(self.points) - 1)
            letter = ESCAPED + self.points[at]
        self.at = at + 1
        self.next = letter

    def get(self: inout[Self]) -> int:
        letter = self.next
        self.step()
        return letter

    def match(self: inout[Self], letter: str) -> bool:
        if self.next != ord(letter):
            return False
        self.step()
        return True

    def tell(self) -> int:
        return self.at - (0 if self.next < 0 else 2 if self.next >= ESCAPED else 1)

    def seek(self: inout[Self], at: int) -> None:
        self.at = at
        self.step()

    def digits(self: inout[Self], most: int, base: int) -> str:
        made = ""
        for _ in range(most):
            letter = self.next
            if not (is_hex(letter) if base == 16 else is_octal(letter) if base == 8 else is_digit(letter)):
                break
            made += chr(letter)
            self.step()
        return made

    def until(self: inout[Self], end: str, name: str) -> str:
        made = ""
        while True:
            letter = self.next
            self.step()
            if letter < 0:
                if made == "":
                    raise self.error("missing " + name)
                raise self.error(f"missing {end}, unterminated name", len(made))
            if letter == ord(end):
                if made == "":
                    raise self.error("missing " + name, 1)
                return made
            made += named(letter)

    def error(self, message: str, offset: int = 0) -> PatternError:
        shown = message
        if not self.is_text:
            shown = "".join([one if one.isascii() else f"\\x{ord(one):02x}" for one in message])
        return PatternError(shown, self.source, self.tell() - offset)

    def check_name(self, name: str, offset: int) -> None:
        if not self.is_text and not name.isascii():
            raise self.error(f"bad character in group name {ascii(name)}", len(name) + offset)
        if not name.isidentifier():
            raise self.error(f"bad character in group name {name!r}", len(name) + offset)

    def coded(self: inout[Self], letter: int, wanted: int) -> int:
        digits = self.digits(wanted, 16)
        if len(digits) != wanted:
            raise self.error(f"incomplete escape \\{chr(letter)}{digits}", len(digits) + 2)
        made = int(digits, 16)
        if made > 1114111:
            raise self.error(f"bad escape \\{chr(letter)}{digits}", len(digits) + 2)
        return made

    def octal(self, digits: str) -> int:
        made = int(digits, 8)
        if made > 255:
            text = f"octal escape value \\{digits} outside of range 0-0o377"
            raise self.error(text, len(digits) + 1)
        return made

    def letter_coded(self: inout[Self], letter: int) -> int:
        if letter == 120:
            return self.coded(letter, 2)
        if self.is_text and letter == 117:
            return self.coded(letter, 4)
        if self.is_text and letter == 85:
            return self.coded(letter, 8)
        if self.is_text and letter == 78:
            if not self.match("{"):
                raise self.error("missing {")
            name = self.until("}", "character name")
            raise self.error("a character by its name is not supported, write it or its number", len(name) + 4)
        return -1

    def plain_escape(self, letter: int) -> int:
        if is_ascii_letter(letter) or is_digit(letter):
            raise self.error("bad escape \\" + chr(letter), 2)
        return letter


class Parser:
    def __init__(self, source: str | bytes, flags: int) -> None:
        self.tokens: Tokens = Tokens(source)
        self.flags: int = flags
        self.names: dict[str, int] = {}
        self.widths: list[tuple[int, int] | None] = [None]
        self.behind: int = -1
        self.asked: dict[int, int] = {}

    def open_group(self: inout[Self], name: str) -> int:
        group = len(self.widths)
        self.widths.append(None)
        if name != "":
            known = self.names.get(name)
            if known is not None:
                text = f"redefinition of group name {name!r} as group {group}; was group {known}"
                raise self.tokens.error(text, len(name) + 1)
            self.names[name] = group
        return group

    def is_closed(self, group: int) -> bool:
        return group < len(self.widths) and self.widths[group] is not None

    def check_behind(self, group: int) -> None:
        if self.behind < 0:
            return
        if not self.is_closed(group):
            raise self.tokens.error("cannot refer to an open group")
        if group >= self.behind:
            raise self.tokens.error("cannot refer to group defined in the same lookbehind subpattern")

    def reference(self, group: int) -> Node:
        width = self.widths[group]
        low, high = (0, 0) if width is None else width
        return holding(Node("ref", group), low, high)

    def set_escape(self: inout[Self], letter: int) -> tuple[int, int, int]:
        known = escape_of(letter)
        if known >= 0:
            return 0, known, known
        category = category_of(letter)
        if category >= 0:
            return 1, category, 0
        coded = self.tokens.letter_coded(letter)
        if coded >= 0:
            return 0, coded, coded
        if is_octal(letter):
            value = self.tokens.octal(chr(letter) + self.tokens.digits(2, 8))
            return 0, value, value
        value = self.tokens.plain_escape(letter)
        return 0, value, value

    def escape(self: inout[Self], letter: int) -> Node:
        if letter == 65:
            return holding(Node("begin"), 0, 0)
        if letter == 98:
            return holding(Node("boundary"), 0, 0)
        if letter == 66:
            return holding(Node("boundary", 1), 0, 0)
        if letter == 90 or letter == 122:
            return holding(Node("end"), 0, 0)
        category = category_of(letter)
        if category >= 0:
            made = Node("set")
            made.items.append((1, category, 0))
            return made
        known = escape_of(letter)
        if known >= 0:
            return Node("letter", known)
        coded = self.tokens.letter_coded(letter)
        if coded >= 0:
            return Node("letter", coded)
        if letter == 48:
            return Node("letter", self.tokens.octal("0" + self.tokens.digits(2, 8)))
        if is_digit(letter):
            return self.numbered(chr(letter))
        return Node("letter", self.tokens.plain_escape(letter))

    def numbered(self: inout[Self], digits: str) -> Node:
        if is_digit(self.tokens.next):
            digits += chr(self.tokens.get())
            if "8" not in digits and "9" not in digits and is_octal(self.tokens.next):
                digits += chr(self.tokens.get())
                return Node("letter", self.tokens.octal(digits))
        group = int(digits)
        if group >= len(self.widths):
            raise self.tokens.error(f"invalid group reference {group}", len(digits))
        if not self.is_closed(group):
            raise self.tokens.error("cannot refer to an open group", len(digits) + 1)
        self.check_behind(group)
        return self.reference(group)

    def choice(self: inout[Self], verbose: bool, is_top: bool) -> Node:
        parts: list[Node] = []
        low = MAX_WIDTH
        high = 0
        is_set = True
        while True:
            part = self.sequence(verbose, is_top and len(parts) == 0)
            low = min(low, part.low)
            high = max(high, part.high)
            is_set = is_set and len(part.parts) == 1 and is_member(part.parts[0])
            parts.append(part)
            if not self.tokens.match("|"):
                break
            if is_top:
                verbose = self.flags & VERBOSE != 0
        if len(parts) == 1:
            return parts.pop()
        whole = holding(Node("all"), low, high)
        if is_set:
            made = Node("set")
            for part in parts:
                one = part.parts[0]
                if one.kind == "letter":
                    made.items.append((0, one.a, one.a))
                made.items.extend(one.items)
            whole.parts.append(made)
            return whole
        made = holding(Node("any of"), low, high)
        made.parts = parts
        whole.parts.append(made)
        return whole

    def sequence(self: inout[Self], verbose: bool, is_first: bool) -> Node:
        made = holding(Node("all"), 0, 0)
        while True:
            letter = self.tokens.next
            if letter < 0 or letter == 124 or letter == 41:
                break
            self.tokens.step()
            if verbose:
                if letter in (32, 9, 10, 13, 11, 12):
                    continue
                if letter == 35:
                    while letter >= 0 and letter != 10:
                        letter = self.tokens.get()
                    continue
            if letter >= ESCAPED:
                made.parts.append(self.escape(letter - ESCAPED))
            elif letter == 91:
                made.parts.append(self.set())
            elif letter == 42 or letter == 43 or letter == 63 or letter == 123:
                self.repeated(made, letter)
            elif letter == 46:
                made.parts.append(Node("any"))
            elif letter == 40:
                found = self.group(verbose, is_first and len(made.parts) == 0)
                if found.kind == "flags":
                    verbose = self.flags & VERBOSE != 0
                elif found.kind != "nothing":
                    made.parts.append(found)
            elif letter == 94:
                made.parts.append(holding(Node("start"), 0, 0))
            elif letter == 36:
                made.parts.append(holding(Node("stop"), 0, 0))
            else:
                made.parts.append(Node("letter", letter))
        low = 0
        high = 0
        for part in made.parts:
            low += part.low
            high = min(high + part.high, MAX_WIDTH)
        return holding(made, low, high)

    def set(self: inout[Self]) -> Node:
        here = self.tokens.tell() - 1
        made = Node("set", 1 if self.tokens.match("^") else 0)
        while True:
            letter = self.tokens.get()
            if letter < 0:
                raise self.tokens.error("unterminated character set", self.tokens.tell() - here)
            if letter == 93 and len(made.items) > 0:
                return made
            one = self.set_escape(letter - ESCAPED) if letter >= ESCAPED else (0, letter, letter)
            if not self.tokens.match("-"):
                made.items.append(one)
                continue
            other = self.tokens.get()
            if other < 0:
                raise self.tokens.error("unterminated character set", self.tokens.tell() - here)
            if other == 93:
                made.items.append(one)
                made.items.append((0, 45, 45))
                return made
            last = self.set_escape(other - ESCAPED) if other >= ESCAPED else (0, other, other)
            if one[0] != 0 or last[0] != 0 or last[1] < one[1]:
                shown = f"{named(letter)}-{named(other)}"
                raise self.tokens.error("bad character range " + shown, len(shown))
            made.items.append((0, one[1], last[1]))

    def counts(self: inout[Self], letter: int, here: int) -> tuple[int, int]:
        if letter == 63:
            return 0, 1
        if letter == 42:
            return 0, -1
        if letter == 43:
            return 1, -1
        if self.tokens.next == 125:
            return -1, -1
        first = self.tokens.digits(1 << 40, 10)
        second = self.tokens.digits(1 << 40, 10) if self.tokens.match(",") else first
        if not self.tokens.match("}"):
            self.tokens.seek(here)
            return -1, -1
        low = 0
        high = -1
        if first != "":
            low = int(first) if len(first) < 18 else MAX_REPEAT
        if second != "":
            high = int(second) if len(second) < 18 else MAX_REPEAT
        if low >= MAX_REPEAT or high >= MAX_REPEAT:
            raise OverflowError("the repetition number is too large")
        if 0 <= high < low:
            raise self.tokens.error("min repeat greater than max repeat", self.tokens.tell() - here)
        return low, high

    def repeated(self: inout[Self], into: inout[Node], letter: int) -> None:
        here = self.tokens.tell()
        low, high = self.counts(letter, here)
        if low < 0:
            into.parts.append(Node("letter", letter))
            return
        offset = self.tokens.tell() - here + 1
        if len(into.parts) == 0 or into.parts[-1].kind in ("begin", "end", "start", "stop", "boundary"):
            raise self.tokens.error("nothing to repeat", offset)
        if into.parts[-1].kind == "repeat":
            raise self.tokens.error("multiple repeat", offset)
        item = into.parts.pop()
        how = 1 if self.tokens.match("?") else 2 if self.tokens.match("+") else 0
        most = MAX_WIDTH if high < 0 and item.high > 0 else item.high * max(high, 0)
        if item.high > 0 and high > 0 and item.high > MAX_WIDTH // high:
            most = MAX_WIDTH
        least = MAX_WIDTH if item.low > 0 and low > MAX_WIDTH // item.low else item.low * low
        made = holding(Node("repeat", low, high, how), least, most)
        made.parts.append(item)
        into.parts.append(made)

    def unfinished(self, start: int) -> PatternError:
        return self.tokens.error("missing ), unterminated subpattern", self.tokens.tell() - start)

    def group(self: inout[Self], verbose: bool, is_first: bool) -> Node:
        start = self.tokens.tell() - 1
        group = -1
        kind = "group"
        added = 0
        removed = 0
        if self.tokens.match("?"):
            letter = self.tokens.get()
            if letter < 0:
                raise self.tokens.error("unexpected end of pattern")
            if letter == 80:
                if not self.tokens.match("<"):
                    return self.named_reference()
                name = self.tokens.until(">", "group name")
                self.tokens.check_name(name, 1)
                group = self.open_group(name)
            elif letter == 35:
                return self.comment(start)
            elif letter == 61 or letter == 33 or letter == 60:
                return self.look(letter, start, verbose)
            elif letter == 40:
                return self.condition(start, verbose)
            elif letter == 62:
                kind = "atomic"
            elif letter != 58:
                if letter >= ESCAPED or chr(letter) not in LETTERS + "-":
                    shown = named(letter)
                    raise self.tokens.error("unknown extension ?" + shown, len(shown) + 1)
                found = self.inline_flags(letter)
                if found is None:
                    if not is_first:
                        text = "global flags not at the start of the expression"
                        raise self.tokens.error(text, self.tokens.tell() - start)
                    return Node("flags")
                added, removed = found
        else:
            group = self.open_group("")
        inner = (verbose or added & VERBOSE != 0) and removed & VERBOSE == 0
        part = self.choice(inner, False)
        if not self.tokens.match(")"):
            raise self.unfinished(start)
        if group >= 0:
            self.widths[group] = (part.low, part.high)
        elif kind == "group" and added == 0 and removed == 0 and part.kind == "all" and len(part.parts) == 1:
            return wrapped(part)
        made = holding(Node(kind, group, added, removed), part.low, part.high)
        made.parts.append(part)
        return made

    def comment(self: inout[Self], start: int) -> Node:
        while True:
            if self.tokens.next < 0:
                raise self.tokens.error("missing ), unterminated comment", self.tokens.tell() - start)
            if self.tokens.get() == 41:
                return Node("nothing")

    def named_reference(self: inout[Self]) -> Node:
        if not self.tokens.match("="):
            letter = self.tokens.get()
            if letter < 0:
                raise self.tokens.error("unexpected end of pattern")
            shown = named(letter)
            raise self.tokens.error("unknown extension ?P" + shown, len(shown) + 2)
        name = self.tokens.until(")", "group name")
        self.tokens.check_name(name, 1)
        group = self.names.get(name)
        if group is None:
            raise self.tokens.error(f"unknown group name {name!r}", len(name) + 1)
        if not self.is_closed(group):
            raise self.tokens.error("cannot refer to an open group", len(name) + 1)
        self.check_behind(group)
        return self.reference(group)

    def look(self: inout[Self], letter: int, start: int, verbose: bool) -> Node:
        is_behind = letter == 60
        before = self.behind
        if is_behind:
            letter = self.tokens.get()
            if letter < 0:
                raise self.tokens.error("unexpected end of pattern")
            if letter != 61 and letter != 33:
                shown = named(letter)
                raise self.tokens.error("unknown extension ?<" + shown, len(shown) + 2)
            if before < 0:
                self.behind = len(self.widths)
        part = self.choice(verbose, False)
        self.behind = before
        if not self.tokens.match(")"):
            raise self.unfinished(start)
        if letter == 33 and len(part.parts) == 0:
            return holding(Node("never"), 0, 0)
        made = holding(Node("look", 1 if is_behind else 0, 1 if letter == 33 else 0), 0, 0)
        made.parts.append(part)
        return made

    def condition(self: inout[Self], start: int, verbose: bool) -> Node:
        name = self.tokens.until(")", "group name")
        if name.isdecimal() and name.isascii():
            group = int(name) if len(name) < 18 else MAX_GROUPS
            if group == 0:
                raise self.tokens.error("bad group number", len(name) + 1)
            if group >= MAX_GROUPS:
                raise self.tokens.error(f"invalid group reference {name}", len(name) + 1)
            if group not in self.asked:
                self.asked[group] = self.tokens.tell() - len(name) - 1
        else:
            self.tokens.check_name(name, 1)
            known = self.names.get(name)
            if known is None:
                raise self.tokens.error(f"unknown group name {name!r}", len(name) + 1)
            group = known
        self.check_behind(group)
        yes = self.sequence(verbose, False)
        low = 0
        high = yes.high
        parts = [yes]
        if self.tokens.match("|"):
            other = self.sequence(verbose, False)
            if self.tokens.next == 124:
                raise self.tokens.error("conditional backref with more than two branches")
            low = min(parts[0].low, other.low)
            high = max(high, other.high)
            parts.append(other)
        if not self.tokens.match(")"):
            raise self.unfinished(start)
        made = holding(Node("if", group), low, high)
        made.parts = parts
        return made

    def flag(self, letter: int, other: str) -> int:
        at = LETTERS.find(chr(letter)) if 0 <= letter < ESCAPED else -1
        if at < 0:
            is_letter = letter < ESCAPED and chr(letter).isalpha()
            raise self.tokens.error("unknown flag" if is_letter else other, 2 if letter >= ESCAPED else 1)
        return FLAGS[at]

    def added_flags(self: inout[Self], letter: int) -> tuple[int, int]:
        added = 0
        while True:
            flag = self.flag(letter, "missing -, : or )")
            if self.tokens.is_text and flag == LOCALE:
                raise self.tokens.error("bad inline flags: cannot use 'L' flag with a str pattern")
            if not self.tokens.is_text and flag == UNICODE:
                raise self.tokens.error("bad inline flags: cannot use 'u' flag with a bytes pattern")
            added |= flag
            if flag & TYPE_FLAGS != 0 and added & TYPE_FLAGS != flag:
                raise self.tokens.error("bad inline flags: flags 'a', 'u' and 'L' are incompatible")
            letter = self.tokens.get()
            if letter < 0:
                raise self.tokens.error("missing -, : or )")
            if letter == 41 or letter == 45 or letter == 58:
                return added, letter

    def removed_flags(self: inout[Self]) -> int:
        removed = 0
        letter = self.tokens.get()
        if letter < 0:
            raise self.tokens.error("missing flag")
        flag = self.flag(letter, "missing flag")
        while True:
            if flag & TYPE_FLAGS != 0:
                raise self.tokens.error("bad inline flags: cannot turn off flags 'a', 'u' and 'L'")
            removed |= flag
            letter = self.tokens.get()
            if letter < 0:
                raise self.tokens.error("missing :")
            if letter == 58:
                return removed
            flag = self.flag(letter, "missing :")

    def inline_flags(self: inout[Self], letter: int) -> tuple[int, int] | None:
        added = 0
        removed = 0
        if letter != 45:
            added, letter = self.added_flags(letter)
        if letter == 41:
            self.flags |= added
            return None
        if letter == 45:
            removed = self.removed_flags()
        if added & removed != 0:
            raise self.tokens.error("bad inline flags: flag turned on and off", 1)
        return added, removed

    def whole(self: inout[Self]) -> Node:
        made = self.choice(self.flags & VERBOSE != 0, True)
        self.flags = fixed_flags(self.tokens.is_text, self.flags)
        if self.tokens.next >= 0:
            raise self.tokens.error("unbalanced parenthesis")
        for group, at in self.asked.items():
            if group >= len(self.widths):
                raise PatternError(f"invalid group reference {group}", self.tokens.source, at)
        return made


def is_member(one: Node) -> bool:
    return one.kind == "letter" or one.kind == "set" and one.a == 0


def wrapped(part: own[Node]) -> Node:
    if part.parts[0].kind in ("repeat", "begin", "end", "start", "stop", "boundary"):
        made = holding(Node("group", -1), part.low, part.high)
        made.parts.append(part)
        return made
    return part.parts.pop()


def fixed_flags(is_text: bool, flags: int) -> int:
    if is_text:
        if flags & LOCALE != 0:
            raise ValueError("cannot use LOCALE flag with a str pattern")
        if flags & ASCII == 0:
            return flags | UNICODE
        if flags & UNICODE != 0:
            raise ValueError("ASCII and UNICODE flags are incompatible")
        return flags
    if flags & UNICODE != 0:
        raise ValueError("cannot use UNICODE flag with a bytes pattern")
    if flags & LOCALE != 0:
        raise ValueError("the LOCALE flag is not supported: a program of typethon has no locale of its own")
    return flags


def parse_pattern(source: str | bytes, flags: int) -> tuple[Node, int, list[str]]:
    parser = Parser(source, flags)
    made = parser.whole()
    names = [""] * len(parser.widths)
    for name, group in parser.names.items():
        names[group] = name
    return made, parser.flags, names


class Template:
    def __init__(self) -> None:
        self.texts: list[str] = [""]
        self.groups: list[int] = []

    def refer(self: inout[Self], group: int) -> None:
        self.groups.append(group)
        self.texts.append("")

    def add(self: inout[Self], text: str) -> None:
        self.texts[-1] += text


def parse_template(source: str | bytes, names: list[str]) -> Template:
    made = Template()
    tokens = Tokens(source)
    while True:
        token = tokens.get()
        if token < 0:
            return made
        if token < ESCAPED:
            made.add(chr(token))
            continue
        letter = token - ESCAPED
        if letter == 103:
            if not tokens.match("<"):
                raise tokens.error("missing <")
            name = tokens.until(">", "group name")
            group = -1
            if name.isdecimal() and name.isascii():
                group = int(name) if len(name) < 18 else MAX_GROUPS
            else:
                tokens.check_name(name, 1)
                if name not in names:
                    raise IndexError(f"unknown group name {name!r}")
                group = names.index(name)
            if group >= len(names):
                raise tokens.error(f"invalid group reference {name}", len(name) + 1)
            made.refer(group)
        elif letter == 48:
            made.add(chr(int("0" + tokens.digits(2, 8), 8) & 255))
        elif is_digit(letter):
            template_number(tokens, made, chr(letter), len(names))
        else:
            known = escape_of(letter)
            if known < 0 and is_ascii_letter(letter):
                raise tokens.error("bad escape \\" + chr(letter), 2)
            made.add(chr(known) if known >= 0 else "\\" + chr(letter))


def template_number(tokens: inout[Tokens], made: inout[Template], digits: str, count: int) -> None:
    if is_digit(tokens.next):
        digits += chr(tokens.get())
        if "8" not in digits and "9" not in digits and is_octal(tokens.next):
            digits += chr(tokens.get())
            made.add(chr(tokens.octal(digits)))
            return
    group = int(digits)
    if group >= count:
        raise tokens.error(f"invalid group reference {group}", len(digits))
    made.refer(group)
