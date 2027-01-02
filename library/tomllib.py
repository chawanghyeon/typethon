from collections.abc import Callable
from datetime import date, datetime, time, timedelta, timezone
from typing import NoReturn, Self

from typethon import inout, own

__all__ = ["TOMLDecodeError", "load", "loads"]

TABLE = 0
ARRAY = 1
VALUE = 2
FROZEN = 1
EXPLICIT = 2
DIGITS = "0123456789"
HEX_DIGITS = "0123456789abcdefABCDEF"
OCT_DIGITS = "01234567"
BIN_DIGITS = "01"
BARE_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
DIGIT_VALUES = "0123456789abcdef"
MAX_INT = 9223372036854775807
MAX_KEY_PARTS = 1000
ESCAPE_NAMES = 'btnfr"\\'
ESCAPE_VALUES = '\b\t\n\f\r"\\'
BLANKS = " \t"
BLANKS_AND_NEWLINE = " \t\n"


class Doc:
    def __init__(self) -> None:
        self.kinds: list[int] = []
        self.held: list[Any] = []
        self.items: list[list[int]] = []
        self.names: list[list[str]] = []
        self.index: dict[str, int] = {}
        root: list[int] = []
        self.kinds.append(TABLE)
        self.held.append(None)
        self.items.append(root)
        labels: list[str] = []
        self.names.append(labels)

    def add(self: inout[Self], kind: int, value: own[Any]) -> int:
        self.kinds.append(kind)
        self.held.append(value)
        children: list[int] = []
        self.items.append(children)
        labels: list[str] = []
        self.names.append(labels)
        return len(self.kinds) - 1

    def link(self: inout[Self], parent: int, name: str, child: int) -> None:
        self.items[parent].append(child)
        self.names[parent].append(name)
        self.index[f"{parent}:{name}"] = child

    def find(self, parent: int, name: str) -> int:
        return self.index.get(f"{parent}:{name}", -1)

    def nest(self: inout[Self], root: int, key: list[str], access_lists: bool) -> int:
        cont = root
        for part in key:
            child = self.find(cont, part)
            if child < 0:
                child = self.add(TABLE, None)
                self.link(cont, part, child)
            cont = child
            if access_lists and self.kinds[cont] == ARRAY:
                if len(self.items[cont]) == 0:
                    return -1
                cont = self.items[cont][-1]
            if self.kinds[cont] != TABLE:
                return -1
        return cont

    def append_table(self: inout[Self], key: list[str]) -> bool:
        parent_key = key[:-1]
        cont = self.nest(0, parent_key, True)
        if cont < 0:
            return False
        last = key[-1]
        existing = self.find(cont, last)
        if existing >= 0 and self.kinds[existing] != ARRAY:
            return False
        fresh = self.add(TABLE, None)
        if existing >= 0:
            self.items[existing].append(fresh)
            return True
        array = self.add(ARRAY, None)
        self.link(cont, last, array)
        self.items[array].append(fresh)
        return True


class Flags:
    def __init__(self) -> None:
        self.own: list[int] = [0]
        self.recursive: list[int] = [0]
        self.index: dict[str, int] = {}
        self.pending_keys: list[list[str]] = []
        self.pending_flags: list[int] = []

    def child(self: inout[Self], parent: int, name: str) -> int:
        at = f"{parent}:{name}"
        if at not in self.index:
            self.own.append(0)
            self.recursive.append(0)
            self.index[at] = len(self.own) - 1
        return self.index[at]

    def mark(self: inout[Self], key: list[str], flag: int, recursive: bool) -> None:
        node = 0
        for part in key:
            node = self.child(node, part)
        if recursive:
            self.recursive[node] = self.recursive[node] | flag
        else:
            self.own[node] = self.own[node] | flag

    def add_pending(self: inout[Self], key: own[list[str]], flag: int) -> None:
        self.pending_keys.append(key)
        self.pending_flags.append(flag)

    def finalize(self: inout[Self]) -> None:
        for i in range(len(self.pending_keys)):
            key = list(self.pending_keys[i])
            flag = self.pending_flags[i]
            self.mark(key, flag, False)
        self.pending_keys.clear()
        self.pending_flags.clear()

    def unset_all(self: inout[Self], key: list[str]) -> None:
        node = 0
        for i in range(len(key) - 1):
            at = f"{node}:{key[i]}"
            if at not in self.index:
                return
            node = self.index[at]
        last = f"{node}:{key[-1]}"
        if last in self.index:
            del self.index[last]

    def has(self, key: list[str], flag: int) -> bool:
        if len(key) == 0:
            return False
        node = 0
        for i in range(len(key) - 1):
            at = f"{node}:{key[i]}"
            if at not in self.index:
                return False
            node = self.index[at]
            if (self.recursive[node] & flag) != 0:
                return True
        at = f"{node}:{key[-1]}"
        if at not in self.index:
            return False
        node = self.index[at]
        return ((self.own[node] | self.recursive[node]) & flag) != 0


def key_repr(key: list[str]) -> str:
    parts = [repr(part) for part in key]
    if len(parts) == 1:
        return "(" + parts[0] + ",)"
    return "(" + ", ".join(parts) + ")"


def where(src: str, pos: int) -> str:
    if pos >= len(src):
        return "end of document"
    before = src[:pos]
    line = before.count("\n") + 1
    if line == 1:
        return f"line 1, column {pos + 1}"
    return f"line {line}, column {pos - before.rindex(chr(10))}"


class TOMLDecodeError(ValueError):
    msg: str
    doc: str
    pos: int
    lineno: int
    colno: int

    def __init__(self, msg: str, doc: str, pos: int) -> None:
        super().__init__(f"{msg} (at {where(doc, pos)})")
        self.msg: str = msg
        self.doc: str = doc
        self.pos: int = pos
        self.lineno: int = doc.count("\n", 0, pos) + 1
        self.colno: int = pos - doc.rfind("\n", 0, pos)


def fail(src: str, pos: int, msg: str) -> NoReturn:
    raise TOMLDecodeError(msg, src, pos)


def skip_chars(src: str, pos: int, chars: str) -> int:
    p = pos
    while p < len(src) and src[p] in chars:
        p += 1
    return p


def illegal(ch: str, multiline: bool) -> bool:
    code = ord(ch)
    if code == 9:
        return False
    if code == 10:
        return not multiline
    return code < 32 or code == 127


def first_illegal(src: str, start: int, end: int, multiline: bool) -> int:
    p = start
    while p < end:
        if illegal(src[p], multiline):
            return p
        p += 1
    return -1


def skip_until(src: str, pos: int, expect: str, multiline: bool, error_on_eof: bool) -> int:
    stop = src.find(expect, pos)
    if stop < 0:
        stop = len(src)
        if error_on_eof:
            fail(src, stop, f"Expected {expect!r}")
    bad = first_illegal(src, pos, stop, multiline)
    if bad >= 0:
        fail(src, bad, f"Found invalid character {src[bad]!r}")
    return stop


def skip_comment(src: str, pos: int) -> int:
    if src[pos : pos + 1] == "#":
        return skip_until(src, pos + 1, "\n", False, False)
    return pos


def skip_comments_and_array_ws(src: str, pos: int) -> int:
    p = pos
    while True:
        before = p
        p = skip_chars(src, p, BLANKS_AND_NEWLINE)
        p = skip_comment(src, p)
        if p == before:
            return p


def hex_value(src: str, pos: int, hex_len: int) -> int:
    value = 0
    for ch in src[pos : pos + hex_len]:
        value = value * 16 + DIGIT_VALUES.find(ch.lower())
    return value


def parse_hex_char(src: str, pos: int, hex_len: int) -> tuple[int, str]:
    text = src[pos : pos + hex_len]
    ok = len(text) == hex_len
    for ch in text:
        if ch not in HEX_DIGITS:
            ok = False
    if not ok:
        fail(src, pos, "Invalid hex value")
    after = pos + hex_len
    code = hex_value(src, pos, hex_len)
    if not ((0 <= code and code <= 55295) or (57344 <= code and code <= 1114111)):
        fail(src, after, "Escaped character is not a Unicode scalar value")
    return after, chr(code)


def simple_escape(escape_id: str) -> str:
    if len(escape_id) != 2 or escape_id[0] != "\\":
        return ""
    at = ESCAPE_NAMES.find(escape_id[1])
    return ESCAPE_VALUES[at] if at >= 0 else ""


def parse_basic_str_escape(src: str, pos: int, multiline: bool) -> tuple[int, str]:
    escape_id = src[pos : pos + 2]
    p = pos + 2
    if multiline and (escape_id == "\\ " or escape_id == "\\\t" or escape_id == "\\\n"):
        if escape_id != "\\\n":
            p = skip_chars(src, p, BLANKS)
            if p >= len(src):
                return p, ""
            if src[p] != "\n":
                fail(src, p, "Unescaped '\\' in a string")
            p += 1
        p = skip_chars(src, p, BLANKS_AND_NEWLINE)
        return p, ""
    if escape_id == "\\u":
        return parse_hex_char(src, p, 4)
    if escape_id == "\\U":
        return parse_hex_char(src, p, 8)
    replacement = simple_escape(escape_id)
    if replacement == "":
        fail(src, p, "Unescaped '\\' in a string")
    return p, replacement


def parse_basic_str(src: str, pos: int, multiline: bool) -> tuple[int, str]:
    result = ""
    start = pos
    p = pos
    while True:
        if p >= len(src):
            fail(src, p, "Unterminated string")
        char = src[p]
        if char == '"':
            if not multiline:
                return p + 1, result + src[start:p]
            if src[p : p + 3] == '"""':
                return p + 3, result + src[start:p]
            p += 1
            continue
        if char == "\\":
            result += src[start:p]
            p, escaped = parse_basic_str_escape(src, p, multiline)
            result += escaped
            start = p
            continue
        if illegal(char, multiline):
            fail(src, p, f"Illegal character {char!r}")
        p += 1


def parse_literal_str(src: str, pos: int) -> tuple[int, str]:
    start = pos + 1
    stop = skip_until(src, start, "'", False, True)
    return stop + 1, src[start:stop]


def parse_multiline_str(src: str, pos: int, literal: bool) -> tuple[int, str]:
    p = pos + 3
    if src[p : p + 1] == "\n":
        p += 1
    result = ""
    delim = '"'
    if literal:
        delim = "'"
        stop = skip_until(src, p, "'''", True, True)
        result = src[p:stop]
        p = stop + 3
    else:
        p, result = parse_basic_str(src, p, True)
    if src[p : p + 1] != delim:
        return p, result
    p += 1
    if src[p : p + 1] != delim:
        return p, result + delim
    p += 1
    return p, result + delim + delim


def is_bare(ch: str) -> bool:
    return ch != "" and ch in BARE_CHARS


def parse_key_part(src: str, pos: int) -> tuple[int, str]:
    ch = src[pos : pos + 1]
    if is_bare(ch):
        p = pos
        while p < len(src) and src[p] in BARE_CHARS:
            p += 1
        return p, src[pos:p]
    if ch == "'":
        return parse_literal_str(src, pos)
    if ch == '"':
        return parse_basic_str(src, pos + 1, False)
    fail(src, pos, "Invalid initial character for a key part")


def parse_key(src: str, pos: int) -> tuple[int, list[str]]:
    p, part = parse_key_part(src, pos)
    key: list[str] = [part]
    p = skip_chars(src, p, BLANKS)
    while True:
        if src[p : p + 1] != ".":
            return p, key
        p += 1
        p = skip_chars(src, p, BLANKS)
        p, part = parse_key_part(src, p)
        key.append(part)
        if len(key) > MAX_KEY_PARTS:
            raise RecursionError(f"TOML key has more than the allowed {MAX_KEY_PARTS} parts")
        p = skip_chars(src, p, BLANKS)


def digit_run(src: str, pos: int, digits: str) -> int:
    if pos >= len(src) or src[pos] not in digits:
        return -1
    p = pos + 1
    while p < len(src):
        if src[p] in digits:
            p += 1
        elif src[p] == "_" and p + 1 < len(src) and src[p + 1] in digits:
            p += 2
        else:
            break
    return p


def int_value(src: str, pos: int, digits: str, base: int) -> int:
    value = 0
    for ch in digits:
        d = DIGIT_VALUES.find(ch.lower())
        if value > (MAX_INT - d) // base:
            fail(src, pos, "Integer does not fit in the 64 bits typethon holds")
        value = value * base + d
    return value


def prefixed_number(src: str, pos: int) -> tuple[int, int]:
    marker = src[pos + 1 : pos + 2]
    if src[pos : pos + 1] != "0" or marker == "" or marker not in "xbo":
        return -1, 0
    base = 16 if marker == "x" else (2 if marker == "b" else 8)
    digits = HEX_DIGITS if base == 16 else (BIN_DIGITS if base == 2 else OCT_DIGITS)
    stop = digit_run(src, pos + 2, digits)
    if stop < 0:
        return -1, 0
    return stop, int_value(src, pos, src[pos + 2 : stop].replace("_", ""), base)


def integer_part(src: str, pos: int) -> int:
    n = len(src)
    p = pos
    if p < n and src[p] in "+-":
        p += 1
    if p >= n:
        return -1
    if src[p] == "0":
        return p + 1
    if src[p] in "123456789":
        return digit_run(src, p, DIGITS)
    return -1


def float_tail(src: str, pos: int) -> tuple[int, bool]:
    n = len(src)
    p = pos
    is_float = False
    if p < n and src[p] == ".":
        fraction = digit_run(src, p + 1, DIGITS)
        if fraction >= 0:
            p = fraction
            is_float = True
    if p < n and src[p] in "eE":
        q = p + 1
        if q < n and src[q] in "+-":
            q += 1
        exponent = digit_run(src, q, DIGITS)
        if exponent >= 0:
            p = exponent
            is_float = True
    return p, is_float


def match_number(src: str, pos: int, float_of: Callable[[str], Any]) -> tuple[int, Any]:
    found, held = prefixed_number(src, pos)
    if found >= 0:
        return found, held
    whole = integer_part(src, pos)
    if whole < 0:
        return -1, None
    p, is_float = float_tail(src, whole)
    text = src[pos:p]
    if is_float:
        return p, float_of(text)
    digits = text.replace("_", "").lstrip("+-")
    value = int_value(src, pos, digits, 10)
    return p, -value if text.startswith("-") else value


def all_digits(src: str, pos: int, count: int) -> bool:
    if pos + count > len(src):
        return False
    for ch in src[pos : pos + count]:
        if ch not in DIGITS:
            return False
    return True


def ranged(src: str, pos: int, low: int, high: int) -> bool:
    if not all_digits(src, pos, 2):
        return False
    value = int(src[pos : pos + 2])
    return low <= value and value <= high


def match_date(src: str, pos: int) -> bool:
    return (
        all_digits(src, pos, 4)
        and src[pos + 4 : pos + 5] == "-"
        and ranged(src, pos + 5, 1, 12)
        and src[pos + 7 : pos + 8] == "-"
        and ranged(src, pos + 8, 1, 31)
    )


def time_end(src: str, pos: int) -> int:
    ok = ranged(src, pos, 0, 23) and src[pos + 2 : pos + 3] == ":" and ranged(src, pos + 3, 0, 59)
    if not (ok and src[pos + 5 : pos + 6] == ":" and ranged(src, pos + 6, 0, 59)):
        return -1
    p = pos + 8
    if src[p : p + 1] == "." and p + 1 < len(src) and src[p + 1] in DIGITS:
        p += 1
        while p < len(src) and src[p] in DIGITS:
            p += 1
    return p


def time_at(src: str, pos: int, end: int, zone: timezone | None) -> time:
    micros = int(src[pos + 9 : end][:6].ljust(6, "0")) if end > pos + 8 else 0
    return time(int(src[pos : pos + 2]), int(src[pos + 3 : pos + 5]), int(src[pos + 6 : pos + 8]), micros, zone)


def zone_at(src: str, pos: int) -> tuple[int, timezone | None]:
    ch = src[pos : pos + 1]
    if ch == "Z" or ch == "z":
        return pos + 1, timezone.utc
    shaped = ranged(src, pos + 1, 0, 23) and src[pos + 3 : pos + 4] == ":" and ranged(src, pos + 4, 0, 59)
    if (ch == "+" or ch == "-") and shaped:
        ahead = timedelta(hours=int(src[pos + 1 : pos + 3]), minutes=int(src[pos + 4 : pos + 6]))
        if not ahead:
            return pos + 6, timezone.utc
        return pos + 6, timezone(ahead if ch == "+" else -ahead)
    return pos, None


def match_datetime(src: str, pos: int) -> tuple[int, Any]:
    if not match_date(src, pos):
        return -1, None
    try:
        day = date(int(src[pos : pos + 4]), int(src[pos + 5 : pos + 7]), int(src[pos + 8 : pos + 10]))
    except ValueError as error:
        raise TOMLDecodeError("Invalid date or datetime", src, pos) from error
    sep = src[pos + 10 : pos + 11]
    stop = time_end(src, pos + 11) if sep == "T" or sep == "t" or sep == " " else -1
    if stop < 0:
        return pos + 10, any_whole(day)
    end, zone = zone_at(src, stop)
    return end, any_whole(datetime.combine(day, time_at(src, pos + 11, stop, zone)))


def string_value(src: str, pos: int, doc: inout[Doc], literal: bool) -> tuple[int, int]:
    quote = "'" if literal else '"'
    if src[pos : pos + 3] == quote + quote + quote:
        p, text = parse_multiline_str(src, pos, literal)
    elif literal:
        p, text = parse_literal_str(src, pos)
    else:
        p, text = parse_basic_str(src, pos + 1, False)
    return p, doc.add(VALUE, any_whole(text))


def parse_value(src: str, pos: int, doc: inout[Doc], float_of: Callable[[str], Any]) -> tuple[int, int]:
    char = src[pos : pos + 1]
    if char == '"' or char == "'":
        return string_value(src, pos, doc, char == "'")
    if char == "t" and src[pos : pos + 4] == "true":
        return pos + 4, doc.add(VALUE, True)
    if char == "f" and src[pos : pos + 5] == "false":
        return pos + 5, doc.add(VALUE, False)
    if char == "[":
        return parse_array(src, pos, doc, float_of)
    if char == "{":
        return parse_inline_table(src, pos, doc, float_of)
    return parse_scalar(src, pos, doc, float_of)


def parse_scalar(src: str, pos: int, doc: inout[Doc], float_of: Callable[[str], Any]) -> tuple[int, int]:
    stamp_end, stamp = match_datetime(src, pos)
    if stamp_end >= 0:
        return stamp_end, doc.add(VALUE, stamp)
    clock_end = time_end(src, pos)
    if clock_end >= 0:
        return clock_end, doc.add(VALUE, any_whole(time_at(src, pos, clock_end, None)))
    number_end, number = match_number(src, pos, float_of)
    if number_end >= 0:
        return number_end, doc.add(VALUE, number)
    for size in (3, 4):
        word = src[pos : pos + size]
        if word[size - 3 :] in ("inf", "nan") and word[: size - 3] in ("", "+", "-"):
            return pos + size, doc.add(VALUE, float_of(word))
    fail(src, pos, "Invalid value")


def parse_array(src: str, pos: int, doc: inout[Doc], float_of: Callable[[str], Any]) -> tuple[int, int]:
    array = doc.add(ARRAY, None)
    p = skip_comments_and_array_ws(src, pos + 1)
    if src[p : p + 1] == "]":
        return p + 1, array
    while True:
        p, item = parse_value(src, p, doc, float_of)
        doc.items[array].append(item)
        p = skip_comments_and_array_ws(src, p)
        c = src[p : p + 1]
        if c == "]":
            return p + 1, array
        if c != ",":
            fail(src, p, "Unclosed array")
        p += 1
        p = skip_comments_and_array_ws(src, p)
        if src[p : p + 1] == "]":
            return p + 1, array


def parse_key_value_pair(src: str, pos: int, doc: inout[Doc], float_of: Callable[[str], Any]) -> tuple[int, list[str], int]:
    p, key = parse_key(src, pos)
    if src[p : p + 1] != "=":
        fail(src, p, "Expected '=' after a key in a key/value pair")
    p += 1
    p = skip_chars(src, p, BLANKS)
    p, value = parse_value(src, p, doc, float_of)
    return p, key, value


def parse_inline_table(src: str, pos: int, doc: inout[Doc], float_of: Callable[[str], Any]) -> tuple[int, int]:
    table = doc.add(TABLE, None)
    local = Flags()
    p = skip_chars(src, pos + 1, BLANKS)
    if src[p : p + 1] == "}":
        return p + 1, table
    while True:
        p, key, value = parse_key_value_pair(src, p, doc, float_of)
        key_parent = key[:-1]
        key_stem = key[-1]
        if local.has(key, FROZEN):
            fail(src, p, f"Cannot mutate immutable namespace {key_repr(key)}")
        cont = doc.nest(table, key_parent, False)
        if cont < 0:
            fail(src, p, "Cannot overwrite a value")
        if doc.find(cont, key_stem) >= 0:
            fail(src, p, f"Duplicate inline table key {key_stem!r}")
        doc.link(cont, key_stem, value)
        p = skip_chars(src, p, BLANKS)
        c = src[p : p + 1]
        if c == "}":
            return p + 1, table
        if c != ",":
            fail(src, p, "Unclosed inline table")
        if doc.kinds[value] != VALUE:
            local.mark(key, FROZEN, True)
        p += 1
        p = skip_chars(src, p, BLANKS)


def create_dict_rule(src: str, pos: int, doc: inout[Doc], flags: inout[Flags]) -> tuple[int, list[str]]:
    p = skip_chars(src, pos + 1, BLANKS)
    p, key = parse_key(src, p)
    if flags.has(key, EXPLICIT) or flags.has(key, FROZEN):
        fail(src, p, f"Cannot declare {key_repr(key)} twice")
    flags.mark(key, EXPLICIT, False)
    if doc.nest(0, key, True) < 0:
        fail(src, p, "Cannot overwrite a value")
    if src[p : p + 1] != "]":
        fail(src, p, "Expected ']' at the end of a table declaration")
    return p + 1, key


def create_list_rule(src: str, pos: int, doc: inout[Doc], flags: inout[Flags]) -> tuple[int, list[str]]:
    p = skip_chars(src, pos + 2, BLANKS)
    p, key = parse_key(src, p)
    if flags.has(key, FROZEN):
        fail(src, p, f"Cannot mutate immutable namespace {key_repr(key)}")
    flags.unset_all(key)
    flags.mark(key, EXPLICIT, False)
    if not doc.append_table(key):
        fail(src, p, "Cannot overwrite a value")
    if src[p : p + 2] != "]]":
        fail(src, p, "Expected ']]' at the end of an array declaration")
    return p + 2, key


def key_value_rule(
    src: str, pos: int, doc: inout[Doc], flags: inout[Flags], header: list[str], float_of: Callable[[str], Any]
) -> int:
    after, key, value = parse_key_value_pair(src, pos, doc, float_of)
    key_parent = key[:-1]
    key_stem = key[-1]
    abs_parent = header + key_parent
    for i in range(1, len(key)):
        cont_key = header + key[:i]
        if flags.has(cont_key, EXPLICIT):
            fail(src, after, f"Cannot redefine namespace {key_repr(cont_key)}")
        flags.add_pending(cont_key, EXPLICIT)
    if flags.has(abs_parent, FROZEN):
        fail(src, after, f"Cannot mutate immutable namespace {key_repr(abs_parent)}")
    cont = doc.nest(0, abs_parent, True)
    if cont < 0:
        fail(src, after, "Cannot overwrite a value")
    if doc.find(cont, key_stem) >= 0:
        fail(src, after, "Cannot overwrite a value")
    if doc.kinds[value] != VALUE:
        flags.mark(header + key, FROZEN, True)
    doc.link(cont, key_stem, value)
    return after


def built(doc: Doc, node: int) -> Any:
    kind = doc.kinds[node]
    if kind == VALUE:
        return raw_copy(doc.held[node])
    if kind == ARRAY:
        return any_of_rows([built(doc, item) for item in doc.items[node]])
    table: dict[str, Any] = {}
    for name, item in zip(doc.names[node], doc.items[node]):
        table[name] = built(doc, item)
    return any_of_table(table)


def statement(
    src: str, pos: int, doc: inout[Doc], flags: inout[Flags], header: list[str], float_of: Callable[[str], Any]
) -> tuple[int, list[str]]:
    char = src[pos]
    if char in BARE_CHARS or char == '"' or char == "'":
        after = key_value_rule(src, pos, doc, flags, header, float_of)
        return skip_chars(src, after, BLANKS), list(header)
    if char == "[":
        flags.finalize()
        if src[pos + 1 : pos + 2] == "[":
            after, table = create_list_rule(src, pos, doc, flags)
        else:
            after, table = create_dict_rule(src, pos, doc, flags)
        return skip_chars(src, after, BLANKS), table
    if char != "#":
        fail(src, pos, "Invalid statement")
    return pos, list(header)


def plain_float(text: str) -> Any:
    return float(text)


def read(s: str, float_of: Callable[[str], Any]) -> Any:
    src = s.replace("\r\n", "\n")
    pos = 0
    doc = Doc()
    flags = Flags()
    header: list[str] = []
    while True:
        pos = skip_chars(src, pos, BLANKS)
        if pos >= len(src):
            break
        if src[pos] == "\n":
            pos += 1
            continue
        pos, header = statement(src, pos, doc, flags, header, float_of)
        pos = skip_comment(src, pos)
        if pos >= len(src):
            break
        if src[pos] != "\n":
            fail(src, pos, "Expected newline or end of document after a statement")
        pos += 1
    return built(doc, 0)


def loads(s: str) -> Any:
    return read(s, plain_float)


def loads__parse_float[T](s: str, *, parse_float: Callable[[str], T]) -> Any:
    return read(s, lambda text: any_whole(parse_float(text)))


def load(fp: inout[BinaryIO]) -> Any:
    return read(fp.read().decode(), plain_float)


def load__parse_float[T](fp: inout[BinaryIO], *, parse_float: Callable[[str], T]) -> Any:
    return read(fp.read().decode(), lambda text: any_whole(parse_float(text)))
