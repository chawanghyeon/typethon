from collections.abc import Callable
from typing import NamedTuple, NoReturn, Self

from typethon import inout, own

__all__ = ["JSONDecodeError", "JSONDecoder", "dump", "dumps", "load", "loads"]
__lacks__ = {
    "JSONEncoder": "call `json.dumps` with `default=`, a function that gives a JSON value for any other object",
}

COMPACT = (",", ":")
SPACED = (", ", ": ")


class JSONDecodeError(ValueError):
    msg: str
    doc: str
    pos: int
    lineno: int
    colno: int

    def __init__(self, msg: str, doc: str, pos: int) -> None:
        self.msg: str = msg
        self.doc: str = doc
        self.pos: int = pos
        self.lineno: int = doc.count("\n", 0, pos) + 1
        self.colno: int = pos - doc.rfind("\n", 0, pos)
        super().__init__(f"{msg}: line {self.lineno} column {self.colno} (char {pos})")


def json_put_text(into: str, at: int, text: str) -> int: ...


def json_quoted(text: str, is_ascii: bool) -> str: ...


def json_text_end(text: str, start: int) -> int: ...


def json_text_state(text: str, start: int) -> int: ...


def json_text_read(text: str, start: int) -> str: ...


def json_float(text: str, start: int, stop: int) -> float: ...


def json_cut(text: str, start: int, stop: int) -> str:
    return byte_cut(text, start, stop)


def float_shown(x: float, allow_nan: bool) -> str:
    if x - x == 0.0:
        return repr(x)
    if not allow_nan:
        raise ValueError(f"Out of range float values are not JSON compliant: {x!r}")
    return "NaN" if x != x else "Infinity" if x > 0.0 else "-Infinity"


class NoHook:
    def answer[T](self, value: T) -> None:
        raw_lacks(
            "`{}` is no JSON value",
            "pass `default=`, a function that gives a JSON value for it, as `default=str`, or write its fields as a dict",
            value,
        )


class Hook[U, R]:
    def __init__(self, function: Callable[[U], R]) -> None:
        self.function: Lent[Callable[[U], R]] = function

    def answer[T](self, value: T) -> R:
        return self.function(value)


class Style(NamedTuple):
    ensure_ascii: bool
    allow_nan: bool
    sort_keys: bool
    indent: int | str | None
    separators: tuple[str, str] | None


class Key:
    def __init__(self, allows_nan: bool) -> None:
        self.allows_nan: bool = allows_nan
        self.kind: str = ""
        self.text: str = ""
        self.number: float = 0.0
        self.whole: int = 0

    def on_none(self: inout[Self]) -> None:
        self.kind = "NoneType"
        self.text = "null"

    def on_bool(self: inout[Self], value: bool) -> None:
        self.on_int(int(value))
        self.text = "true" if value else "false"

    def on_int(self: inout[Self], value: int) -> None:
        self.kind = "int"
        self.text = str(value)
        self.number = float(value)
        self.whole = value

    def on_float(self: inout[Self], value: float) -> None:
        self.kind = "int"
        self.text = float_shown(value, self.allows_nan)
        self.number = value
        self.whole = int(value) if abs(value) < 9e18 else 0

    def on_str(self: inout[Self], value: str) -> None:
        self.kind = "str"
        self.text = value

    def on_other[T](self: inout[Self], value: T) -> None:
        raw_lacks(
            "a JSON object has text keys, and `{}` is none that `json.dumps` turns into text",
            "make the key a text, as in `{str(key): value for key, value in d.items()}`",
            value,
        )


def key_of[K](key: K, allows_nan: bool) -> Key:
    made = Key(allows_nan)
    raw_visit(made, key)
    return made


def sorted_keys[D](table: D, allows_nan: bool) -> list[int]:
    kinds: list[str] = []
    rows: list[tuple[float, int, str, int]] = []
    for key in table:
        made = key_of(key, allows_nan)
        if kinds and (kinds[0] != made.kind or made.kind == "NoneType"):
            raise TypeError(f"'<' not supported between instances of '{made.kind}' and '{kinds[0]}'")
        kinds.append(made.kind)
        text = made.text if made.kind == "str" else ""
        rows.append((made.number, made.whole, text, table.find(key, raw_hash(key))))
    rows.sort()
    return [at for _, _, _, at in rows]


class Writer[H]:
    def __init__(self, style: Style, hook: own[H]) -> None:
        self.hook: H = hook
        self.out: TextMaker = TextMaker()
        self.is_ascii: bool = style.ensure_ascii
        self.allows_nan: bool = style.allow_nan
        self.sorts: bool = style.sort_keys
        self.is_indented: bool = style.indent is not None
        indent = style.indent
        self.indent: str = " " * indent if isinstance(indent, int) else indent or ""
        usual = SPACED if indent is None else (",", ": ")
        separators = style.separators or usual
        self.comma: str = separators[0]
        self.colon: str = separators[1]
        self.depth: int = 0

    def line(self: inout[Self]) -> None:
        self.out.add("\n")
        for _ in range(self.depth):
            self.out.add(self.indent)

    @inner
    def next(self: inout[Self], is_first: bool) -> None:
        if not is_first:
            self.out.add(self.comma)
        if self.is_indented:
            self.line()

    @inner
    def open(self: inout[Self], byte: int) -> None:
        self.out.add_byte(byte)
        self.depth += 1

    @inner
    def close(self: inout[Self], byte: int, is_empty: bool) -> None:
        self.depth -= 1
        if self.is_indented and not is_empty:
            self.line()
        self.out.add_byte(byte)

    def on_none(self: inout[Self]) -> None:
        self.out.add("null")

    def on_bool(self: inout[Self], value: bool) -> None:
        self.out.add("true" if value else "false")

    def on_int(self: inout[Self], value: int) -> None:
        show_int(self.out, value)

    def on_float(self: inout[Self], value: float) -> None:
        if value - value == 0.0:
            show_float(self.out, value)
        else:
            self.out.add(float_shown(value, self.allows_nan))

    def on_str(self: inout[Self], value: str) -> None:
        self.out.reserve(raw_text_bytes(value) + 2)
        size = json_put_text(self.out.text, self.out.size, value)
        if size < 0:
            self.out.add(json_quoted(value, self.is_ascii))
        else:
            self.out.size += size
            self.out.letters += size

    def on_list[L](self: inout[Self], items: L) -> None:
        is_first = True
        self.open(91)
        for item in items:
            self.next(is_first)
            is_first = False
            raw_visit(self, item)
        self.close(93, is_first)

    def on_tuple[L](self: inout[Self], items: L) -> None:
        self.on_list(items)

    def on_parts(self: inout[Self]) -> None:
        self.open(91)

    def on_part(self: inout[Self], at: int) -> None:
        self.next(at == 0)

    def on_parts_end(self: inout[Self], count: int) -> None:
        self.close(93, count == 0)

    def on_keys(self: inout[Self], order: str) -> str:
        self.open(123)
        return "".join([f"{key};" for key in sorted(key_list(order))]) if self.sorts else order

    def on_key(self: inout[Self], order: str, key: str) -> None:
        self.next(order.startswith(key + ";"))
        self.on_str(key)
        self.out.add(self.colon)

    def on_keys_end(self: inout[Self], order: str) -> None:
        self.close(125, not order)

    def put_key[K](self: inout[Self], key: K) -> None:
        if isinstance(key, str):
            self.on_str(key)
        elif isinstance(key, bool):
            self.out.add('"true"' if key else '"false"')
        elif isinstance(key, int):
            self.out.add(f'"{key}"')
        elif isinstance(key, float):
            self.out.add(f'"{float_shown(key, self.allows_nan)}"')
        elif key is None:
            self.out.add('"null"')
        else:
            self.on_str(key_of(key, self.allows_nan).text)

    def on_dict[D](self: inout[Self], table: D) -> None:
        is_first = True
        self.open(123)
        if self.sorts:
            for at in sorted_keys(table, self.allows_nan):
                self.next(is_first)
                is_first = False
                self.put_key(raw_at(table.keys_at, at))
                self.out.add(self.colon)
                raw_visit(self, raw_at(table.values_at, at))
        else:
            for key, item in table.items():
                self.next(is_first)
                is_first = False
                self.put_key(key)
                self.out.add(self.colon)
                raw_visit(self, item)
        self.close(125, is_first)

    def on_Any(self: inout[Self], x: Any) -> None:
        value = x.value
        if isinstance(value, str):
            self.on_str(value)
        elif isinstance(value, Held[dict[str, Any]]):
            self.on_dict(value.read())
        elif isinstance(value, Held[list[Any]]):
            self.on_list(value.read())
        elif isinstance(value, bool):
            self.on_bool(value)
        elif isinstance(value, int):
            self.on_int(value)
        elif isinstance(value, float):
            self.on_float(value)
        elif value is None:
            self.on_none()
        elif isinstance(value, Held[Kept]):
            raise TypeError(f"Object of type {value.read().name()} is not JSON serializable")
        else:
            self.on_list(value)

    def on_other[T](self: inout[Self], value: T) -> None:
        raw_visit(self, self.hook.answer(value))


@mixes
def dumps[T](
    obj: T,
    *,
    skipkeys: bool = False,
    ensure_ascii: bool = True,
    check_circular: bool = True,
    allow_nan: bool = True,
    cls: None = None,
    indent: int | str | None = None,
    separators: tuple[str, str] | None = None,
    default: None = None,
    sort_keys: bool = False,
) -> str:
    writer: Writer[NoHook] = Writer(Style(ensure_ascii, allow_nan, sort_keys, indent, separators), NoHook())
    raw_visit(writer, obj)
    return writer.out.done()


@mixes
def dumps__default[T, R](
    obj: T,
    *,
    skipkeys: bool = False,
    ensure_ascii: bool = True,
    check_circular: bool = True,
    allow_nan: bool = True,
    cls: None = None,
    indent: int | str | None = None,
    separators: tuple[str, str] | None = None,
    default: Callable[[Beyond[T]], R],
    sort_keys: bool = False,
) -> str:
    writer: Writer[Hook[Beyond[T], R]] = Writer(Style(ensure_ascii, allow_nan, sort_keys, indent, separators), Hook(default))
    raw_visit(writer, obj)
    return writer.out.done()


@mixes
def dump[T, F](
    obj: T,
    fp: inout[F],
    *,
    skipkeys: bool = False,
    ensure_ascii: bool = True,
    check_circular: bool = True,
    allow_nan: bool = True,
    cls: None = None,
    indent: int | str | None = None,
    separators: tuple[str, str] | None = None,
    default: None = None,
    sort_keys: bool = False,
) -> None:
    writer: Writer[NoHook] = Writer(Style(ensure_ascii, allow_nan, sort_keys, indent, separators), NoHook())
    raw_visit(writer, obj)
    fp.write(writer.out.done())


@mixes
def dump__default[T, F, R](
    obj: T,
    fp: inout[F],
    *,
    skipkeys: bool = False,
    ensure_ascii: bool = True,
    check_circular: bool = True,
    allow_nan: bool = True,
    cls: None = None,
    indent: int | str | None = None,
    separators: tuple[str, str] | None = None,
    default: Callable[[Beyond[T]], R],
    sort_keys: bool = False,
) -> None:
    writer: Writer[Hook[Beyond[T], R]] = Writer(Style(ensure_ascii, allow_nan, sort_keys, indent, separators), Hook(default))
    raw_visit(writer, obj)
    fp.write(writer.out.done())


class Plain:
    def table(self, pairs: own[list[tuple[str, Any]]]) -> Any:
        return Any(None)

    def number(self, text: str, is_whole: bool) -> Any:
        return Any(None)

    def constant(self, name: str) -> Any:
        return Any(float(name))


class Hooks[T, P, F, I, C]:
    def __init__(
        self,
        of_table: Callable[[own[dict[str, Any]]], T] | None,
        of_pairs: Callable[[own[list[tuple[str, Any]]]], P] | None,
        of_float: Callable[[str], F] | None,
        of_int: Callable[[str], I] | None,
        of_constant: Callable[[str], C] | None,
    ) -> None:
        self.of_table: Lent[Callable[[own[dict[str, Any]]], T] | None] = of_table
        self.of_pairs: Lent[Callable[[own[list[tuple[str, Any]]]], P] | None] = of_pairs
        self.of_float: Lent[Callable[[str], F] | None] = of_float
        self.of_int: Lent[Callable[[str], I] | None] = of_int
        self.of_constant: Lent[Callable[[str], C] | None] = of_constant

    def table(self, pairs: own[list[tuple[str, Any]]]) -> Any:
        if self.of_pairs is not None:
            return self.of_pairs(pairs)
        table = dict(pairs)
        if self.of_table is not None:
            return self.of_table(table)
        return Any(hold(table))

    def number(self, text: str, is_whole: bool) -> Any:
        if is_whole:
            return Any(int(text)) if self.of_int is None else self.of_int(text)
        return Any(float(text)) if self.of_float is None else self.of_float(text)

    def constant(self, name: str) -> Any:
        return Any(float(name)) if self.of_constant is None else self.of_constant(name)


class Reader[H]:
    def __init__(self, text: str, hooks: own[H]) -> None:
        self.hooks: H = hooks
        self.text: str = text
        self.size: int = raw_text_bytes(text)
        self.at: int = 0

    def fail(self, message: str, at: int) -> NoReturn:
        raise JSONDecodeError(message, self.text, len(json_cut(self.text, 0, min(at, self.size))))

    @inner
    def peek(self) -> int:
        return raw_text_byte(self.text, self.at) if self.at < self.size else -1

    @inner
    def skip(self: inout[Self]) -> int:
        while self.at < self.size:
            byte = raw_text_byte(self.text, self.at)
            if byte > 32 or (byte != 32 and byte != 10 and byte != 13 and byte != 9):
                return byte
            self.at += 1
        return -1

    def word(self: inout[Self], word: str) -> None:
        end = self.at + len(word)
        if end > self.size or json_cut(self.text, self.at, end) != word:
            self.fail("Expecting value", self.at)
        self.at = end

    def hard_text(self: inout[Self], start: int) -> str:
        end = json_text_state(self.text, start)
        if end < 0:
            at, why = divmod(-end, 8)
            if why == 1:
                self.fail("Unterminated string starting at", at)
            if why == 2:
                self.fail("Invalid control character at", at)
            if why == 3:
                self.fail("Invalid \\escape", at)
            if why == 4:
                self.fail("Invalid \\uXXXX escape", at)
            self.fail("A half of a surrogate pair, which no text holds", at)
        self.at = end + 1
        return json_text_read(self.text, start)

    @inner
    def read_text(self: inout[Self]) -> str:
        start = self.at + 1
        end = json_text_end(self.text, start)
        if end < 0:
            return self.hard_text(start)
        self.at = end + 1
        return json_cut(self.text, start, end)

    def digits_end(self, at: int) -> int:
        while at < self.size and 48 <= raw_text_byte(self.text, at) <= 57:
            at += 1
        return at

    def fraction_end(self, whole: int) -> int:
        end = whole
        if end < self.size and raw_text_byte(self.text, end) == 46:
            after = self.digits_end(end + 1)
            end = after if after > end + 1 else end
        if end < self.size and raw_text_byte(self.text, end) | 32 == 101:
            start = end + 1
            if start < self.size and raw_text_byte(self.text, start) in (43, 45):
                start += 1
            after = self.digits_end(start)
            end = after if after > start else end
        return end

    def number(self: inout[Self], byte: int) -> Any:
        if isinstance(self.hooks, Plain):
            return self.plain_number(byte)
        else:
            start = self.at
            first = start + 1 if byte == 45 else start
            if first >= self.size or not 48 <= raw_text_byte(self.text, first) <= 57:
                self.fail("Expecting value", start)
            whole = first + 1 if raw_text_byte(self.text, first) == 48 else self.digits_end(first)
            self.at = self.fraction_end(whole)
            return self.hooks.number(json_cut(self.text, start, self.at), self.at == whole)

    def plain_number(self: inout[Self], byte: int) -> int | float:
        start = self.at
        first = start + 1 if byte == 45 else start
        if first >= self.size or not 48 <= raw_text_byte(self.text, first) <= 57:
            self.fail("Expecting value", start)
        value = raw_text_byte(self.text, first) - 48
        whole = first + 1
        if value > 0:
            while whole < self.size and 48 <= raw_text_byte(self.text, whole) <= 57:
                if whole - first < 18:
                    value = value * 10 + raw_text_byte(self.text, whole) - 48
                whole += 1
        end = self.fraction_end(whole)
        self.at = end
        if end > whole:
            return json_float(self.text, start, end)
        if whole - first > 18:
            return int(json_cut(self.text, start, whole))
        return -value if byte == 45 else value

    def start(self: inout[Self], close: int) -> bool:
        self.at += 1
        if self.skip() != close:
            return True
        self.at += 1
        return False

    @inner
    def goes_on(self: inout[Self], close: int, what: str) -> bool:
        byte = self.skip()
        if byte == close:
            self.at += 1
            return False
        comma = self.at
        if byte != 44:
            self.fail("Expecting ',' delimiter", comma)
        self.at += 1
        if self.skip() == close:
            self.fail(f"Illegal trailing comma before end of {what}", comma)
        return True

    @inner
    def key(self: inout[Self]) -> str:
        if self.peek() != 34:
            self.fail("Expecting property name enclosed in double quotes", self.at)
        key = self.read_text()
        if self.skip() != 58:
            self.fail("Expecting ':' delimiter", self.at)
        self.at += 1
        self.skip()
        return key

    def hooked_table(self: inout[Self]) -> Any:
        pairs: list[tuple[str, Any]] = []
        more = self.start(125)
        while more:
            key = self.key()
            pairs.append((key, self.take_Any()))
            more = self.goes_on(125, "object")
        return self.hooks.table(pairs)

    def table(self: inout[Self]) -> Any:
        if not isinstance(self.hooks, Plain):
            return self.hooked_table()
        table: dict[str, Any] = {}
        more = self.start(125)
        while more:
            key = self.key()
            table[key] = self.take_Any()
            more = self.goes_on(125, "object")
        return Any(hold(table))

    def rows(self: inout[Self]) -> Any:
        rows: list[Any] = []
        more = self.start(93)
        while more:
            rows.append(self.take_Any())
            more = self.goes_on(93, "array")
        return Any(hold(rows))

    def negative(self: inout[Self]) -> Any:
        if self.at + 1 < self.size and raw_text_byte(self.text, self.at + 1) == 73:
            self.word("-Infinity")
            return self.hooks.constant("-Infinity")
        return self.number(45)

    def special(self: inout[Self], byte: int) -> Any:
        if byte == 116:
            self.word("true")
            return Any(True)
        if byte == 102:
            self.word("false")
            return Any(False)
        if byte == 110:
            self.word("null")
            return Any(None)
        if byte == 78:
            self.word("NaN")
            return self.hooks.constant("NaN")
        if byte == 73:
            self.word("Infinity")
            return self.hooks.constant("Infinity")
        if byte == 45:
            return self.negative()
        self.fail("Expecting value", self.at)

    def take_Any(self: inout[Self]) -> Any:
        byte = self.peek()
        if byte == 34:
            return Any(self.read_text())
        if 48 <= byte <= 57:
            return self.number(byte)
        if byte == 123:
            return self.table()
        if byte == 91:
            return self.rows()
        return self.special(byte)

    def unread(self) -> NoReturn:
        raise LookupError()

    def sees(self, kind: str) -> bool:
        byte = self.peek()
        if kind == "str":
            return byte == 34
        if kind == "NoneType":
            return byte == 110
        if kind == "bool":
            return byte in (116, 102)
        if kind == "list":
            return byte == 91
        if kind == "dict":
            return byte == 123
        if kind == "tuple" or not (48 <= byte <= 57 or byte == 45):
            return False
        whole = self.digits_end(self.at + 1)
        is_whole = self.fraction_end(whole) == whole
        return is_whole == (kind == "int")

    def take_none(self: inout[Self]) -> None:
        if self.peek() != 110:
            self.unread()
        self.word("null")

    def take_bool(self: inout[Self]) -> bool:
        byte = self.peek()
        if byte == 116:
            self.word("true")
            return True
        if byte != 102:
            self.unread()
        self.word("false")
        return False

    def take_str(self: inout[Self]) -> str:
        if self.peek() != 34:
            self.unread()
        return self.read_text()

    def take_number(self: inout[Self]) -> int | float:
        byte = self.peek()
        if not (48 <= byte <= 57 or byte == 45):
            self.unread()
        return self.plain_number(byte)

    def take_int(self: inout[Self]) -> int:
        value = self.take_number()
        if isinstance(value, int):
            return value
        self.unread()

    def take_float(self: inout[Self]) -> float:
        value = self.take_number()
        if isinstance(value, int):
            return float(value)
        return value

    def take_list[T](self: inout[Self]) -> list[T]:
        rows: list[T] = []
        if self.peek() != 91:
            self.unread()
        more = self.start(93)
        while more:
            rows.append(raw_take_as(self, rows))
            more = self.goes_on(93, "array")
        return rows

    def take_tuple[T](self: inout[Self]) -> tuple[T, ...]:
        rows: list[T] = self.take_list()
        return tuple(rows)

    def take_set[T](self: inout[Self]) -> set[T]:
        rows: list[T] = self.take_list()
        return set(rows)

    def take_dict[K, T](self: inout[Self]) -> dict[str, T]:
        table: dict[str, T] = {}
        if self.peek() != 123:
            self.unread()
        more = self.start(125)
        while more:
            key = self.key()
            table[key] = raw_take_as(self, table)
            more = self.goes_on(125, "object")
        return table

    def take_keys[T](self: inout[Self]) -> T:
        made: T = self.take_Any()
        return made

    def take_part(self: inout[Self], at: int) -> None:
        if at == 0:
            if self.peek() != 91:
                self.unread()
            self.at += 1
        else:
            if self.skip() != 44:
                self.unread()
            self.at += 1
        self.skip()

    def take_parts_end(self: inout[Self]) -> None:
        if self.skip() != 93:
            self.unread()
        self.at += 1

    def finish(self: inout[Self]) -> None:
        if self.skip() >= 0:
            self.fail("Extra data", self.at)


def wide_codec(data: bytes) -> str:
    starts = [data[at] != 0 if at < len(data) else False for at in range(4)]
    if data.startswith((b"\xff\xfe\0\0", b"\0\0\xfe\xff")):
        return "utf-32"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    if data.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if len(data) >= 4:
        if not starts[0]:
            return "utf-16-be" if starts[1] else "utf-32-be"
        if not starts[1]:
            return "utf-16-le" if starts[2] or starts[3] else "utf-32-le"
    elif len(data) == 2:
        if not starts[0]:
            return "utf-16-be"
        if not starts[1]:
            return "utf-16-le"
    return "utf-8"


def text_of(s: str | bytes | bytearray) -> str:
    if isinstance(s, str):
        if s.startswith("\ufeff"):
            raise JSONDecodeError("Unexpected UTF-8 BOM (decode using utf-8-sig)", s, 0)
        return s
    data = bytes_seen(s)
    codec = wide_codec(data)
    if codec not in ("utf-8", "utf-8-sig"):
        raise UnicodeError(f"JSON in {codec}: decode the bytes first, as in `json.loads(data.decode('{codec}'))`")
    return data[3:].decode() if codec == "utf-8-sig" else data.decode()


def parsed[H](text: str, hooks: own[H]) -> Any:
    reader = Reader(text, hooks)
    reader.skip()
    made = reader.take_Any()
    reader.finish()
    return made


def read_typed[T](text: str) -> T:
    rows: list[T] = []
    reader = Reader(text, Plain())
    try:
        reader.skip()
        rows.append(raw_take_as(reader, rows))
        reader.finish()
        return rows.pop()
    except (LookupError, ValueError, OverflowError):
        pass
    made: T = parsed(text, Plain())
    return made


def loads(
    s: str | bytes | bytearray,
    *,
    cls: None = None,
    object_hook: None = None,
    parse_float: None = None,
    parse_int: None = None,
    parse_constant: None = None,
    object_pairs_hook: None = None,
) -> Any:
    return parsed(text_of(s), Plain())


def loads__typed[T](
    s: str | bytes | bytearray,
    cls: None,
    object_hook: None,
    parse_float: None,
    parse_int: None,
    parse_constant: None,
    object_pairs_hook: None,
) -> T:
    return read_typed(text_of(s))


def loads__hooked[T, P, F, I, C](
    s: str | bytes | bytearray,
    *,
    cls: None = None,
    object_hook: Callable[[own[dict[str, Any]]], T] | None = None,
    parse_float: Callable[[str], F] | None = None,
    parse_int: Callable[[str], I] | None = None,
    parse_constant: Callable[[str], C] | None = None,
    object_pairs_hook: Callable[[own[list[tuple[str, Any]]]], P] | None = None,
) -> Any:
    return parsed(text_of(s), Hooks(object_hook, object_pairs_hook, parse_float, parse_int, parse_constant))


loads__object_hook = loads__hooked
loads__parse_float = loads__hooked
loads__parse_int = loads__hooked
loads__parse_constant = loads__hooked
loads__object_pairs_hook = loads__hooked


def load[S](
    fp: inout[S],
    *,
    cls: None = None,
    object_hook: None = None,
    parse_float: None = None,
    parse_int: None = None,
    parse_constant: None = None,
    object_pairs_hook: None = None,
) -> Any:
    return parsed(text_of(fp.read()), Plain())


def load__typed[T, S](
    fp: inout[S],
    cls: None,
    object_hook: None,
    parse_float: None,
    parse_int: None,
    parse_constant: None,
    object_pairs_hook: None,
) -> T:
    return read_typed(text_of(fp.read()))


def load__hooked[S, T, P, F, I, C](
    fp: inout[S],
    *,
    cls: None = None,
    object_hook: Callable[[own[dict[str, Any]]], T] | None = None,
    parse_float: Callable[[str], F] | None = None,
    parse_int: Callable[[str], I] | None = None,
    parse_constant: Callable[[str], C] | None = None,
    object_pairs_hook: Callable[[own[list[tuple[str, Any]]]], P] | None = None,
) -> Any:
    hooks = Hooks(object_hook, object_pairs_hook, parse_float, parse_int, parse_constant)
    return parsed(text_of(fp.read()), hooks)


load__object_hook = load__hooked
load__parse_float = load__hooked
load__parse_int = load__hooked
load__parse_constant = load__hooked
load__object_pairs_hook = load__hooked


class JSONDecoder:
    def __init__(self) -> None:
        self.hooks: Plain = Plain()

    def decode(self, s: str) -> Any:
        return parsed(s, Plain())

    def raw_decode(self, s: str, idx: int = 0) -> tuple[Any, int]:
        reader = Reader(s, Plain())
        if idx < 0:
            raise ValueError("idx cannot be negative")
        reader.at = raw_text_bytes(s[:idx])
        made = reader.take_Any()
        return made, len(byte_cut(s, 0, reader.at))
