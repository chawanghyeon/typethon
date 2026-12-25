from __future__ import annotations

import copy
from typing import Final, Self

from typethon import inout, own
from typethon.libraries.email.addresses.definitions import (
    DateParts,
    date_text,
    days_before,
    quote,
    read_date,
    zone_text,
)
from typethon.libraries.email.coding.definitions import (
    BLANKS,
    HEADER_WIDTH,
    NO_LIMIT,
    HeaderParseError,
    shortest_word,
    unquoted_word,
)

PYTHON: int = 0
FOLDING: int = 0
LEAF: Final = 0
WORD_LEAF: Final = 1
SPACE_LEAF: Final = 2
MARK_LEAF: Final = 3
PARTS: Final = 4
FIXED_PARTS: Final = 5
QUOTED_PARTS: Final = 6
VALUE_PARTS: Final = 7
PARAMETERS: Final = 8
UNBLOCK: Final = -1
WORD_CHROME: Final = 12
PLAIN_VALUE: Final = 0
DATE_VALUE: Final = 1
ADDRESS_VALUE: Final = 2
ID_VALUE: Final = 3
IDS_VALUE: Final = 4
OPTIONS_VALUE: Final = 5
TOKEN_VALUE: Final = 6
ENDS: Final = '()<>@,:;.\\"[]'
PHRASE_STOPS: Final = ")<>@,:;\\[]"
UNRESERVED: Final = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-~"
ADDRESS_NAMES: Final = ("from", "to", "cc", "bcc", "sender", "reply-to")
RESENT_NAMES: Final = ("resent-from", "resent-to", "resent-cc", "resent-bcc", "resent-sender", "resent-reply-to")


def header_kind(name: str) -> int:
    key = name.lower()
    if key in ADDRESS_NAMES or key in RESENT_NAMES:
        return ADDRESS_VALUE
    if key in ("date", "orig-date", "resent-date"):
        return DATE_VALUE
    if key == "message-id":
        return ID_VALUE
    if key in ("in-reply-to", "references") and PYTHON >= 313:
        return IDS_VALUE
    if key in ("content-type", "content-disposition"):
        return OPTIONS_VALUE
    return TOKEN_VALUE if key in ("mime-version", "content-transfer-encoding") else PLAIN_VALUE


def is_single(name: str) -> bool:
    key = name.lower()
    return key in ADDRESS_NAMES or key in ("subject", "date", "orig-date") or header_kind(key) >= ID_VALUE


def holds_any(text: str, letters: str) -> bool:
    for letter in text:
        if letter in letters:
            return True
    return False


def word_end(text: str, at: int) -> int:
    if not text.startswith("=?", at):
        return -1
    mark = text.find("?", at + 2)
    if mark <= at + 2 or text[mark + 1 : mark + 3].lower() not in ("q?", "b?"):
        return -1
    end = text.find("?=", mark + 3)
    if end < 0 or "?" in text[mark + 3 : end]:
        return -1
    return end + 2


def decoded_word(word: str) -> str:
    parts = word.split("?")
    charset = parts[1].partition("*")[0]
    data = unquoted_word(parts[3]) if parts[2].lower() == "q" else unpacked_word(parts[3])
    return data.decode(charset, "replace")


def unpacked_word(text: str) -> bytes:
    left = len(text) % 4
    return ttw__native_b64_decode(text + "===="[: 4 - left] if left > 0 else text, b"+/", False)


def segments(text: str) -> list[tuple[bool, str]]:
    out: list[tuple[bool, str]] = []
    plain = 0
    after_word = False
    at = text.find("=?")
    while at >= 0:
        end = word_end(text, at)
        if end < 0:
            at = text.find("=?", at + 2)
            continue
        before = text[plain:at]
        if before != "" and not (after_word and before.strip(" \t") == ""):
            out.append((False, before))
        out.append((True, decoded_word(text[at:end])))
        after_word = True
        plain = end
        at = text.find("=?", end)
    if plain < len(text):
        out.append((False, text[plain:]))
    return out


def decoded_text(text: str) -> str:
    if "=?" not in text:
        return text
    return "".join([part for _, part in segments(text)])


def blank_runs(text: str) -> list[str]:
    out: list[str] = []
    start = 0
    for at in range(1, len(text) + 1):
        if at == len(text) or (text[at] in BLANKS) != (text[start] in BLANKS):
            out.append(text[start:at])
            start = at
    return out


class Node:
    def __init__(self, kind: int, text: str, free: bool, blank: bool, kids: own[list[int]]) -> None:
        self.kind: int = kind
        self.text: str = text
        self.free: bool = free
        self.blank: bool = blank
        self.kids: list[int] = kids


class Tree:
    def __init__(self, text: str) -> None:
        self.nodes: list[Node] = []
        self.options: list[tuple[str, str]] = []
        self.text: str = text
        self.pos: int = 0
        self.name: str = ""
        self.user: str = ""
        self.host: str = ""

    def leaf(self: inout[Self], kind: int, text: str) -> int:
        self.nodes.append(Node(kind, text, kind != MARK_LEAF, kind == SPACE_LEAF, []))
        return len(self.nodes) - 1

    def branch(self: inout[Self], kind: int, kids: own[list[int]]) -> int:
        text = "".join([self.nodes[kid].text for kid in kids])
        free = kind != FIXED_PARTS and kind != VALUE_PARTS
        for kid in kids:
            free = free and self.nodes[kid].free
        blank = len(kids) > 0 and self.nodes[kids[0]].blank
        shown = f'"{quote(text)}"' if kind == QUOTED_PARTS else text
        self.nodes.append(Node(kind, shown, free, blank, kids))
        return len(self.nodes) - 1

    def words(self: inout[Self], kind: int, text: str) -> list[int]:
        out: list[int] = []
        for run in blank_runs(text):
            out.append(self.leaf(SPACE_LEAF if run[0] in BLANKS else kind, run))
        return out

    def plain(self: inout[Self], kind: int, text: str) -> int:
        kids: list[int] = []
        for encoded, part in segments(text):
            if encoded:
                inner = self.words(LEAF, part)
                kids.append(self.branch(PARTS, inner))
            else:
                kids.extend(self.words(LEAF, part))
        return self.branch(kind, kids)

    def refuse(self) -> None:
        text = self.text
        raise NotImplementedError(f"typethon reads an address as 'Name <user@host>' or 'user@host', not {text!r}")

    def here(self) -> str:
        return self.text[self.pos : self.pos + 1]

    def stops(self, letters: str) -> bool:
        letter = self.here()
        return letter == "" or letter in letters

    def run(self: inout[Self], ends: str) -> str:
        start = self.pos
        while not self.stops(ends):
            self.pos += 1
        return self.text[start : self.pos]

    def blanks(self: inout[Self]) -> list[int]:
        start = self.pos
        while self.here() == " " or self.here() == "\t":
            self.pos += 1
        if self.pos == start:
            return []
        inner = self.leaf(SPACE_LEAF, self.text[start : self.pos])
        return [self.branch(PARTS, [inner])]

    def has_angle(self) -> bool:
        quoted = False
        at = self.pos
        while at < len(self.text):
            letter = self.text[at]
            if letter == "\\":
                at += 1
            elif letter == '"':
                quoted = not quoted
            elif not quoted and letter in "<,":
                return letter == "<"
            at += 1
        return False

    def address(self: inout[Self]) -> int:
        self.name = ""
        self.user = ""
        self.host = ""
        body = self.name_address() if self.has_angle() else self.spec()
        if not self.stops(","):
            self.refuse()
        mailbox = self.branch(PARTS, [body])
        return self.branch(PARTS, [mailbox])

    def name_address(self: inout[Self]) -> int:
        kids: list[int] = []
        if self.text[self.pos :].lstrip(" \t")[:1] != "<":
            kids.append(self.phrase())
        kids.append(self.angle())
        return self.branch(PARTS, kids)

    def phrase(self: inout[Self]) -> int:
        kids: list[int] = []
        pieces: list[str] = []
        first = 1 if self.here() == " " or self.here() == "\t" else 0
        while not self.stops(PHRASE_STOPS):
            if self.here() == ".":
                self.pos += 1
                pieces.append(".")
                kids.append(self.leaf(LEAF, "."))
            else:
                kids.append(self.word(pieces))
        last = len(pieces)
        if last > first and pieces[last - 1] == " ":
            last -= 1
        self.name = "".join(pieces[first:last])
        return self.branch(PARTS, kids)

    def word(self: inout[Self], pieces: inout[list[str]]) -> int:
        kids = self.blanks()
        if len(kids) > 0:
            pieces.append(" ")
        end = word_end(self.text, self.pos)
        if self.here() == '"':
            kids.append(self.quoted(pieces))
        elif end >= 0:
            kids.append(self.encoded(end, pieces))
        elif self.stops(ENDS):
            if len(kids) == 0:
                self.refuse()
            return kids[0]
        else:
            atom = self.run(ENDS + BLANKS)
            pieces.append(atom)
            kids.append(self.leaf(LEAF, atom))
        tail = self.blanks()
        joined = PYTHON >= 313 and end >= 0 and word_end(self.text, self.pos) >= 0
        if len(tail) > 0 and not joined:
            pieces.append(" ")
            kids.append(tail[0])
        return self.branch(PARTS, kids)

    def encoded(self: inout[Self], end: int, pieces: inout[list[str]]) -> int:
        text = decoded_word(self.text[self.pos : end])
        self.pos = end
        for run in blank_runs(text):
            pieces.append(" " if run[0] in BLANKS else run)
        kids = self.words(WORD_LEAF, text)
        return self.branch(PARTS, kids)

    def quoted(self: inout[Self], pieces: inout[list[str]]) -> int:
        out: list[str] = []
        self.pos += 1
        while self.here() != '"':
            if word_end(self.text, self.pos) >= 0:
                self.refuse()
            if self.here() == "\\":
                self.pos += 1
            if self.here() == "":
                self.refuse()
            out.append(self.here())
            self.pos += 1
        self.pos += 1
        text = "".join(out)
        pieces.append(text)
        kids = self.words(WORD_LEAF, text)
        return self.branch(QUOTED_PARTS, kids)

    def angle(self: inout[Self]) -> int:
        kids = self.blanks()
        if self.here() != "<":
            self.refuse()
        self.pos += 1
        kids.append(self.leaf(LEAF, "<"))
        if self.here() != ">":
            kids.append(self.spec())
        if self.here() != ">":
            self.refuse()
        self.pos += 1
        kids.append(self.leaf(LEAF, ">"))
        kids.extend(self.blanks())
        return self.branch(PARTS, kids)

    def spec(self: inout[Self]) -> int:
        pieces: list[str] = []
        if self.text[self.pos :].lstrip(" \t")[:1] == '"':
            token = self.word(pieces)
            self.user = "".join(pieces).strip(" \t")
        else:
            token = self.dotted(pieces)
            self.user = "".join(pieces)
        local = self.branch(FIXED_PARTS, [token])
        if self.here() != "@":
            return self.branch(FIXED_PARTS, [local])
        self.pos += 1
        at = self.leaf(LEAF, "@")
        held: list[str] = []
        host = self.dotted(held)
        self.host = "".join(held)
        domain = self.branch(FIXED_PARTS, [host])
        return self.branch(FIXED_PARTS, [local, at, domain])

    def dotted(self: inout[Self], pieces: inout[list[str]]) -> int:
        kids = self.blanks()
        text = self.run('()<>@,:;\\"[] \t')
        if text == "" or text.startswith(".") or text.endswith(".") or ".." in text:
            self.refuse()
        pieces.append(text)
        inner: list[int] = []
        for at, part in enumerate(text.split(".")):
            if at > 0:
                inner.append(self.leaf(LEAF, "."))
            inner.append(self.leaf(LEAF, part))
        kids.append(self.branch(PARTS, inner))
        kids.extend(self.blanks())
        return self.branch(PARTS, kids)

    def shown(self) -> str:
        user = f'"{quote(self.user)}"' if holds_any(self.user, '()<>@,:;\\"[] \t') else self.user
        spec = user if self.host == "" else f"{user}@{self.host}"
        if self.name == "":
            return "<>" if spec == "" else spec
        name = f'"{quote(self.name)}"' if holds_any(self.name, ENDS) else self.name
        return f"{name} <{spec}>"

    def read(self: inout[Self], out: inout[list[str]]) -> int:
        kids: list[int] = []
        while self.pos < len(self.text):
            rest = self.text[self.pos :].lstrip(" \t")
            if rest == "" or rest.startswith(","):
                kids.extend(self.blanks())
            else:
                kids.append(self.address())
                out.append(self.shown())
            if self.here() == ",":
                self.pos += 1
                kids.append(self.leaf(MARK_LEAF, ","))
        return self.branch(PARTS, kids)


def percent_bytes(data: bytes) -> str:
    out: list[str] = []
    for byte in data:
        letter = chr(byte)
        out.append(letter if letter in UNRESERVED else f"%{byte:02X}")
    return "".join(out)


def percent_text(text: str) -> str:
    return percent_bytes(text.encode("utf-8"))


def option_texts(text: str) -> list[str]:
    out: list[str] = []
    start = 0
    quoted = False
    escape = False
    for at, letter in enumerate(text):
        if escape:
            escape = False
        elif letter == "\\":
            escape = quoted
        elif letter == '"':
            quoted = not quoted
        elif letter == ";" and not quoted:
            out.append(text[start:at].strip())
            start = at + 1
    out.append(text[start:].strip())
    return out


def unescaped(text: str) -> str:
    out: list[str] = []
    escape = False
    for letter in text:
        if letter == "\\" and not escape:
            escape = True
        else:
            out.append(letter)
            escape = False
    return "".join(out)


def option_value(text: str) -> str:
    if len(text) > 1 and text.startswith('"') and text.endswith('"'):
        return unescaped(text[1 : len(text) - 1])
    return text


def percent_decoded(text: str) -> str:
    parts = text.split("'", 2)
    if len(parts) < 3:
        return text
    pieces = parts[2].split("%")
    out: list[bytes] = [pieces[0].encode("utf-8")]
    for piece in pieces[1:]:
        try:
            out.append(bytes([int(piece[:2], 16)]))
            out.append(piece[2:].encode("utf-8"))
        except ValueError:
            out.append(b"%" + piece.encode("utf-8"))
    return b"".join(out).decode("utf-8" if parts[0] == "" else parts[0], "replace")


def read_options(texts: list[str]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for text in texts:
        name, mark, value = text.partition("=")
        key = name.strip()
        given = option_value(value.strip())
        if key.endswith("*"):
            out.append((key[: len(key) - 1], percent_decoded(given)))
        elif key != "":
            out.append((key, given if mark != "" else ""))
    return out


def shown_option(name: str, value: str) -> str:
    return name if value == "" else f'{name}="{quote(value)}"'


def options_shown(text: str) -> str:
    texts = option_texts(text)
    options = [shown_option(name, value) for name, value in read_options(texts[1:])]
    return texts[0] if len(options) == 0 else texts[0] + "; " + "; ".join(options)


def is_real_date(found: DateParts) -> bool:
    if not (1 <= found.year <= 9999 and 1 <= found.month <= 12 and 0 <= found.hour <= 23):
        return False
    if not (0 <= found.minute <= 59 and 0 <= found.second <= 59 and abs(found.zone) < 86400):
        return False
    year = found.year + 1 if found.month == 12 else found.year
    size = days_before(year, found.month % 12 + 1, 1) - days_before(found.year, found.month, 1)
    return 1 <= found.day <= size


def date_shown(text: str) -> str | None:
    found = read_date(text)
    if found is None or not is_real_date(found):
        return None
    zone = zone_text(found.zone) if found.zoned else "-0000"
    weekday = (days_before(found.year, found.month, found.day) + 3) % 7
    clock = f"{found.hour:02d}:{found.minute:02d}:{found.second:02d} {zone}"
    return date_text(found.year, found.month, found.day, weekday, clock)


def addresses_shown(text: str) -> str:
    out: list[str] = []
    tree = Tree(text)
    tree.read(out)
    return ", ".join(out)


def decoded_value(name: str, value: str) -> str:
    kind = header_kind(name)
    if kind == ADDRESS_VALUE:
        return addresses_shown(value)
    if kind == OPTIONS_VALUE:
        return options_shown(value)
    if kind == DATE_VALUE:
        date = date_shown(value)
        return value if date is None else date
    return decoded_text(value) if kind == PLAIN_VALUE else value


def id_parts(tree: inout[Tree], text: str) -> int:
    kids: list[int] = []
    at = 0
    while at < len(text):
        start = at
        at = text.find("<", start + 1)
        if at < 0:
            at = len(text)
        piece = text[start:at]
        inner: list[int] = []
        if piece.startswith("<"):
            inner.append(tree.leaf(LEAF, "<"))
        inner.extend(tree.words(LEAF, piece.removeprefix("<")))
        kids.append(tree.branch(FIXED_PARTS, inner))
    return tree.branch(PARTS, kids)


def read_option_tree(tree: inout[Tree], source: str) -> None:
    texts = option_texts(source)
    kids = [tree.leaf(LEAF, texts[0])]
    if len(texts) > 1:
        tree.options = read_options(texts[1:])
        shown = [shown_option(key, value) for key, value in tree.options]
        kids.append(tree.leaf(LEAF, ";"))
        kids.append(tree.leaf(PARAMETERS, " " + "; ".join(shown)))
    tree.branch(VALUE_PARTS, kids)


def value_tree(name: str, source: str) -> Tree:
    kind = header_kind(name)
    tree = Tree(source)
    if kind == ADDRESS_VALUE:
        found: list[str] = []
        tree.read(found)
    elif kind == ID_VALUE or kind == IDS_VALUE:
        id_parts(tree, source)
    elif kind == OPTIONS_VALUE:
        read_option_tree(tree, source)
    elif kind == DATE_VALUE:
        date = date_shown(source)
        tree.plain(PARTS, "" if date is None else date)
    elif kind == PLAIN_VALUE:
        tree.plain(PARTS, source)
    else:
        tree.plain(FIXED_PARTS, source)
    return tree


class Folder:
    def __init__(self, tree: own[Tree], width: int, wide: bool) -> None:
        self.tree: Tree = tree
        self.width: int = width
        self.wide: bool = wide
        self.lines: list[str] = [""]
        self.parts: list[int] = []
        self.blocked: int = 0
        self.wanted: bool = False
        self.word_at: int = -1
        self.after_word: bool = False
        self.lead: str = ""

    def last(self) -> str:
        return self.lines[len(self.lines) - 1]

    def add(self: inout[Self], text: str) -> None:
        self.lines[len(self.lines) - 1] += text

    def set_last(self: inout[Self], text: str) -> None:
        self.lines[len(self.lines) - 1] = text

    def steal(self: inout[Self]) -> str:
        line = self.last()
        if not line.endswith((" ", "\t")):
            return ""
        blank = line[len(line) - 1 :]
        rest = line[: len(line) - 1]
        if rest == "" and FOLDING == 2:
            self.lines.pop()
        else:
            self.set_last(rest)
        return blank

    def expand(self: inout[Self], part: int) -> None:
        for at in range(len(self.tree.nodes[part].kids) - 1, -1, -1):
            self.parts.append(self.tree.nodes[part].kids[at])

    def run(self: inout[Self], root: int) -> list[str]:
        self.expand(root)
        while len(self.parts) > 0:
            part = self.parts.pop()
            if part == UNBLOCK:
                self.blocked -= 1
            elif self.tree.nodes[part].kind == PARAMETERS:
                self.put_options()
            else:
                self.place(part)
        return self.lines[:]

    def place(self: inout[Self], part: int) -> None:
        text = self.tree.nodes[part].text
        if not self.wanted:
            word = self.tree.nodes[part].kind == WORD_LEAF
            self.wanted = holds_any(text, ENDS + "\r\n" if word else "\r\n")
        if not self.wide and not text.isascii():
            self.wanted = True
        if self.wanted and self.blocked == 0 and self.encode(part, text):
            return
        self.put_text(part, text)

    def encode(self: inout[Self], part: int, text: str) -> bool:
        kind = self.tree.nodes[part].kind
        free = self.tree.nodes[part].free
        self.wanted = False
        if not free:
            self.word_at = -1
            if kind != MARK_LEAF and kind != VALUE_PARTS and self.put_folded(part):
                return True
        if kind >= PARTS:
            self.expand(part)
            return True
        if free:
            self.put_word(text)
            self.after_word = True
            self.lead = ""
        return free

    def put_folded(self: inout[Self], part: int) -> bool:
        inner = Folder(copy.deepcopy(self.tree), self.width, self.wide)
        lines = inner.run(part)
        if len(lines) != 1:
            return False
        if len(lines[0]) > self.width - len(self.last()):
            blank = self.steal()
            self.lines.append(blank)
        self.add(lines[0])
        self.after_word = False
        return True

    def still_word(self: inout[Self], text: str) -> None:
        self.after_word = self.after_word and text.strip(" \t") == ""

    def put_text(self: inout[Self], part: int, text: str) -> None:
        kind = self.tree.nodes[part].kind
        if len(text) <= self.width - len(self.last()):
            self.add(text)
            self.still_word(text)
            return
        self.lead = ""
        if kind != MARK_LEAF and kind != VALUE_PARTS and len(text) + 1 <= self.width and self.put_below(part, text):
            line = self.last()
            self.lead = line[: len(line) - len(line.lstrip(" \t"))]
            self.word_at = -1
        elif kind >= PARTS:
            self.open_long(part)
        elif self.tree.nodes[part].free and self.blocked == 0:
            self.parts.append(part)
            self.wanted = True
        elif not self.put_below(part, text):
            self.add(text)
            self.still_word(text)

    def put_below(self: inout[Self], part: int, text: str) -> bool:
        blank = self.steal()
        if blank == "" and not self.tree.nodes[part].blank:
            return False
        self.lines.append(blank + text)
        self.still_word(text)
        return True

    def open_long(self: inout[Self], part: int) -> None:
        if not self.tree.nodes[part].free:
            self.blocked += 1
            self.parts.append(UNBLOCK)
        if self.tree.nodes[part].kind != QUOTED_PARTS:
            self.expand(part)
            return
        texts = [self.tree.nodes[kid].text for kid in self.tree.nodes[part].kids]
        self.parts.append(self.tree.leaf(WORD_LEAF, '"'))
        for at in range(len(texts) - 1, -1, -1):
            self.parts.append(self.tree.leaf(WORD_LEAF, quote(texts[at])))
        self.parts.append(self.tree.leaf(WORD_LEAF, '"'))

    def word_text(self: inout[Self], given: str) -> str:
        text = given
        line = self.last()
        if self.word_at >= 0:
            text = decoded_text(line[self.word_at :] + given)
            self.set_last(line[: self.word_at])
            if FOLDING > 0:
                return text
        elif FOLDING == 2 and self.after_word:
            kept = line.rstrip(" \t")
            blank = line[len(kept) :]
            self.set_last(kept if blank == "" else kept + " ")
            return blank + text
        if text.startswith((" ", "\t")):
            if len(self.last()) == self.width:
                blank = self.steal()
                self.lines.append(blank)
            self.add(text[:1])
            text = text[1:]
        return text

    def put_word(self: inout[Self], given: str) -> None:
        text = self.word_text(given)
        tail = text[len(text) - 1 :] if text.endswith((" ", "\t")) else ""
        if WORD_CHROME + 1 >= self.width:
            raise HeaderParseError("max_line_length is too small to fit an encoded word")
        if self.word_at < 0:
            self.word_at = len(self.last())
        self.put_words(text[: len(text) - len(tail)])
        self.add(tail)

    def put_words(self: inout[Self], text: str) -> None:
        rest = text
        while rest != "":
            room = self.width - len(self.last())
            space = room - WORD_CHROME - (len(self.lead) if FOLDING == 1 else 0)
            if space <= 0:
                self.start_line()
                continue
            if FOLDING == 1 and self.lead != "" and len(self.lines) > 1 and len(self.last()) == 1:
                self.add(shortest_word(self.lead, "utf-8"))
            self.lead = ""
            taken = min(space, len(rest))
            word = shortest_word(rest[:taken], "utf-8")
            while len(word) > room:
                taken -= 1
                word = shortest_word(rest[:taken], "utf-8")
            self.add(word)
            rest = rest[taken:]
            if rest != "":
                self.lines.append(" ")
                self.word_at = 1

    def start_line(self: inout[Self]) -> None:
        blank = self.steal() if FOLDING == 2 else ""
        self.lines.append(" " if blank == "" else blank)
        if FOLDING == 2:
            self.word_at = 1

    def put_options(self: inout[Self]) -> None:
        for at in range(len(self.tree.options)):
            name, value = self.tree.options[at]
            if not self.last().rstrip().endswith(";"):
                self.add(";")
            plain = self.wide or value.isascii()
            text = f'{name}="{quote(value)}"' if plain else f"{name}*=utf-8''{percent_text(value)}"
            if len(self.last()) + len(text) + 1 < self.width:
                self.add(" " + text)
            elif len(text) + 2 <= self.width:
                self.lines.append(" " + text)
            else:
                self.put_sections(name, value, "us-ascii''" if plain and not self.wide else "utf-8''")
        self.after_word = False

    def put_sections(self: inout[Self], name: str, value: str, charset: str) -> None:
        rest = value
        frame = charset
        section = 0
        limit = self.width
        while rest != "":
            chrome = len(name) + len(str(section)) + 3 + len(frame)
            if limit <= chrome + 3:
                limit = HEADER_WIDTH
            most = limit - chrome - 2
            taken = min(most, len(rest))
            text = percent_text(rest[:taken])
            while len(text) > most:
                taken -= 1
                text = percent_text(rest[:taken])
            rest = rest[taken:]
            end = "" if rest == "" else ";"
            self.lines.append(f" {name}*{section}*={frame}{text}{end}")
            frame = ""
            section += 1


def folded(name: str, source: str, width: int, wide: bool) -> str:
    tree = value_tree(name, source)
    value = len(tree.nodes) - 1
    title = tree.leaf(LEAF, name)
    colon = tree.leaf(LEAF, ":")
    kids = [tree.branch(FIXED_PARTS, [title, colon])]
    if len(tree.nodes[value].kids) > 0:
        space = tree.leaf(SPACE_LEAF, " ")
        kids.append(tree.branch(PARTS, [space]))
        kids.append(value)
    root = tree.branch(PARTS, kids)
    folder = Folder(tree, NO_LIMIT if width == 0 else width, wide)
    return "\n".join(folder.run(root)) + "\n"
