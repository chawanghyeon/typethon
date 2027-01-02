from collections.abc import Iterable, Iterator
from typing import Self

from typethon import inout, own

from _dialects import (
    QUOTE_ALL,
    QUOTE_MINIMAL,
    QUOTE_NONE,
    QUOTE_NONNUMERIC,
    Dialect,
    Error,
    excel,
    excel_tab,
    get_dialect,
    list_dialects,
    made_dialect,
    register_dialect,
    unix_dialect,
    unregister_dialect,
)

__all__ = [
    "QUOTE_ALL",
    "QUOTE_MINIMAL",
    "QUOTE_NONE",
    "QUOTE_NONNUMERIC",
    "Dialect",
    "DictReader",
    "DictWriter",
    "Error",
    "excel",
    "excel_tab",
    "field_size_limit",
    "get_dialect",
    "list_dialects",
    "reader",
    "register_dialect",
    "unix_dialect",
    "unregister_dialect",
    "writer",
]
__lacks__ = {
    "QUOTE_NOTNULL": "write `QUOTE_MINIMAL` or `QUOTE_ALL`",
    "QUOTE_STRINGS": "write `QUOTE_NONNUMERIC`, which puts quotes around each text too",
    "Sniffer": "name the delimiter: `csv.reader(f, delimiter=\";\")`",
}

OTHER = 0
LINE_END = 1
DELIMITER = 2
QUOTE = 3
ESCAPE = 4

ROW_START = 0
FIELD_START = 1
IN_FIELD = 2
ESCAPED = 3
AFTER_ESCAPED_END = 4
IN_QUOTES = 5
ESCAPED_IN_QUOTES = 6
AFTER_QUOTE = 7
ROW_END = 8

most_letters: list[int] = [131072]


def field_size_limit(new_limit: int | None = None) -> int:
    global most_letters
    before = most_letters[0]
    if new_limit is not None:
        most_letters[0] = new_limit
    return before


class Marks:
    def __init__(self, form: Dialect) -> None:
        quote = form.quotechar
        self.__delimiter: str = form.delimiter
        self.__quote: str = "" if quote is None or form.quoting == QUOTE_NONE else quote
        self.__escape: str = form.escapechar or ""
        self.delimiter: int = first_byte(self.__delimiter)
        self.quote: int = first_byte(self.__quote)
        self.escape: int = first_byte(self.__escape)

    def kind(self, text: str, at: int) -> int:
        byte = raw_text_byte(text, at)
        if byte == 10 or byte == 13:
            return LINE_END
        if byte == self.delimiter and is_here(text, at, self.__delimiter):
            return DELIMITER
        if byte == self.quote and is_here(text, at, self.__quote):
            return QUOTE
        if byte == self.escape and is_here(text, at, self.__escape):
            return ESCAPE
        return OTHER

    def next_in_field(self, text: str, start: int) -> int:
        size = raw_text_bytes(text)
        delimiter, escape = self.delimiter, self.escape
        at = start
        while at < size:
            byte = raw_text_byte(text, at)
            if (byte == delimiter or byte == escape or byte == 10 or byte == 13) and self.kind(text, at) != OTHER:
                return at
            at += 1
        return size

    def next_in_quotes(self, text: str, start: int) -> int:
        size = raw_text_bytes(text)
        quote, escape = self.quote, self.escape
        at = start
        while at < size:
            byte = raw_text_byte(text, at)
            if (byte == quote or byte == escape) and self.kind(text, at) in (QUOTE, ESCAPE):
                return at
            at += 1
        return size


def first_byte(char: str) -> int:
    return raw_text_byte(char, 0) if char != "" else -1


def is_here(text: str, at: int, char: str) -> bool:
    size = raw_text_bytes(char)
    return size == 1 or at + size <= raw_text_bytes(text) and bytes_text(text, at, at + size) == char


def each_line(lines: Iterable[str]) -> Iterator[str]:
    for line in lines:
        yield line


@holds
class Reader:
    def __init__(self, lines: own[Iterator[str]], form: Dialect) -> None:
        if form.quoting == QUOTE_NONNUMERIC:
            raise ValueError("a row of texts and floats has no type: read with `QUOTE_MINIMAL` and call `float(...)`")
        self.__lines: Iterator[str] = lines
        self.__form: Dialect = form
        self.__marks: Marks = Marks(form)
        self.__most: int = most_letters[0]
        self.__count: int = 0
        self.__state: int = ROW_START
        self.__made: TextMaker = TextMaker()
        self.__row: list[str] = []

    @property
    def dialect(self) -> Dialect:
        return self.__form

    @property
    def line_num(self) -> int:
        return self.__count

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> list[str]:
        self.__state = ROW_START
        self.__made = TextMaker()
        self.__row = []
        while True:
            if not self.__lines.step():
                self.__stop()
                break
            self.__count += 1
            line = self.__lines.given()
            at = 0
            while at < raw_text_bytes(line):
                at = self.__after(line, at)
            self.__end_line()
            if self.__state == ROW_START:
                break
        row, self.__row = self.__row, []
        return row

    @inner
    def __stop(self: inout[Self]) -> None:
        if self.__made.size == 0 and self.__state != IN_QUOTES:
            raise StopIteration
        if self.__form.strict:
            raise Error("unexpected end of data")
        self.__save()

    @inner
    def __save(self: inout[Self]) -> None:
        self.__row.append(self.__made.whole())
        self.__made = TextMaker()

    @inner
    def __add(self: inout[Self], line: str, start: int, end: int) -> None:
        if end > start:
            part = bytes_text(line, start, end)
            self.__must_fit(part)
            self.__made.add(part)

    @inner
    def __must_fit(self, part: str) -> None:
        if self.__made.letters + raw_text_letters(part) > self.__most:
            raise Error(f"field larger than field limit ({self.__most})")

    @inner
    def __end_line(self: inout[Self]) -> None:
        state = self.__state
        if state == FIELD_START or state == IN_FIELD or state == AFTER_QUOTE:
            self.__save()
            self.__state = ROW_START
        elif state == ESCAPED or state == ESCAPED_IN_QUOTES:
            self.__add("\n", 0, 1)
            self.__state = IN_FIELD if state == ESCAPED else IN_QUOTES
        elif state == ROW_END:
            self.__state = ROW_START

    @inner
    def __after(self: inout[Self], line: str, at: int) -> int:
        state = self.__state
        if state == IN_FIELD or state == AFTER_ESCAPED_END:
            return self.__in_field(line, at)
        if state == IN_QUOTES:
            return self.__in_quotes(line, at)
        if state == ROW_START or state == FIELD_START:
            return self.__field_start(line, at)
        if state == AFTER_QUOTE:
            return self.__after_quote(line, at)
        if state == ROW_END:
            if self.__marks.kind(line, at) != LINE_END:
                raise Error("new-line character seen in unquoted field - do you need to open the file with newline=''?")
            return at + 1
        return self.__escaped(line, at)

    @inner
    def __field_start(self: inout[Self], line: str, at: int) -> int:
        kind = self.__marks.kind(line, at)
        if kind == LINE_END and self.__state == ROW_START:
            self.__state = ROW_END
            return at + 1
        if kind == QUOTE:
            return self.__quoted(line, at + letter_bytes(line, at))
        if self.__form.skipinitialspace and raw_text_byte(line, at) == 32:
            self.__state = FIELD_START
            return at + 1
        if kind == OTHER:
            end = self.__marks.next_in_field(line, at)
            if end == raw_text_bytes(line) or self.__marks.kind(line, end) != ESCAPE:
                self.__take(line, at, end)
                return self.__field_end(line, end)
        self.__state = IN_FIELD
        return at

    @inner
    def __take(self: inout[Self], line: str, start: int, end: int) -> None:
        part = bytes_text(line, start, end)
        self.__must_fit(part)
        self.__row.append(part)

    @inner
    def __quoted(self: inout[Self], line: str, at: int) -> int:
        end = self.__marks.next_in_quotes(line, at)
        if end < raw_text_bytes(line) and self.__marks.kind(line, end) == QUOTE:
            after = end + letter_bytes(line, end)
            if after < raw_text_bytes(line) and self.__marks.kind(line, after) in (DELIMITER, LINE_END):
                self.__take(line, at, end)
                return self.__field_end(line, after)
        self.__state = IN_QUOTES
        return at

    @inner
    def __field_end(self: inout[Self], line: str, end: int) -> int:
        if end == raw_text_bytes(line):
            self.__state = ROW_START
            return end
        is_delimiter = self.__marks.kind(line, end) == DELIMITER
        self.__state = FIELD_START if is_delimiter else ROW_END
        return end + letter_bytes(line, end)

    @inner
    def __in_field(self: inout[Self], line: str, at: int) -> int:
        end = self.__marks.next_in_field(line, at)
        self.__add(line, at, end)
        if end == raw_text_bytes(line):
            return end
        if self.__marks.kind(line, end) == ESCAPE:
            self.__state = ESCAPED
            return end + letter_bytes(line, end)
        self.__save()
        return self.__field_end(line, end)

    @inner
    def __in_quotes(self: inout[Self], line: str, at: int) -> int:
        end = self.__marks.next_in_quotes(line, at)
        self.__add(line, at, end)
        if end == raw_text_bytes(line):
            return end
        is_quote = self.__marks.kind(line, end) == QUOTE
        doubles = self.__form.doublequote
        self.__state = ESCAPED_IN_QUOTES if not is_quote else AFTER_QUOTE if doubles else IN_FIELD
        return end + letter_bytes(line, end)

    @inner
    def __after_quote(self: inout[Self], line: str, at: int) -> int:
        kind = self.__marks.kind(line, at)
        end = at + letter_bytes(line, at)
        if kind == QUOTE:
            self.__add(line, at, end)
            self.__state = IN_QUOTES
            return end
        if kind == DELIMITER or kind == LINE_END:
            self.__save()
            return self.__field_end(line, at)
        if self.__form.strict:
            raise Error(f"'{self.__form.delimiter}' expected after '{self.__form.quotechar}'")
        self.__add(line, at, end)
        self.__state = IN_FIELD
        return end

    @inner
    def __escaped(self: inout[Self], line: str, at: int) -> int:
        end = at + letter_bytes(line, at)
        self.__add(line, at, end)
        if self.__state == ESCAPED_IN_QUOTES:
            self.__state = IN_QUOTES
        else:
            self.__state = AFTER_ESCAPED_END if self.__marks.kind(line, at) == LINE_END else IN_FIELD
        return end


def letter_bytes(text: str, at: int) -> int:
    first = raw_text_byte(text, at)
    return 1 if first < 128 else 2 if first < 224 else 3 if first < 240 else 4


def reader(
    csvfile: Iterable[str],
    dialect: str | Dialect | None = None,
    *,
    delimiter: str | None = None,
    doublequote: bool | None = None,
    escapechar: str | None = None,
    lineterminator: str | None = None,
    quotechar: str | None = None,
    quoting: int | None = None,
    skipinitialspace: bool | None = None,
    strict: bool | None = None,
) -> Reader:
    form = made_dialect(
        dialect, delimiter, doublequote, escapechar, lineterminator, quotechar, quoting, skipinitialspace, strict
    )
    return Reader(each_line(csvfile), form)


@holds
class DictRows:
    def __init__(self, rows: own[Reader], names: own[list[str] | None], restval: str | None) -> None:
        self.__rows: Reader = rows
        self.__names: list[str] | None = names
        self.__rest: str | None = restval
        self.__count: int = 0

    @property
    def dialect(self) -> Dialect:
        return self.__rows.dialect

    @property
    def line_num(self) -> int:
        return self.__count

    @property
    def fieldnames(self: inout[Self]) -> list[str] | None:
        self.__read_names()
        return raw_copy(self.__names)

    @inner
    def __read_names(self: inout[Self]) -> None:
        if self.__names is None:
            self.__names = next(self.__rows, None)
        self.__count = self.__rows.line_num

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> dict[str, str]:
        if self.__count == 0:
            self.__read_names()
        row = next(self.__rows)
        self.__count = self.__rows.line_num
        while len(row) == 0:
            row = next(self.__rows)
        self.__count = self.__rows.line_num
        made: dict[str, str] = {}
        names = self.__names
        wanted = 0 if names is None else len(names)
        if len(row) > wanted:
            raise Error(f"line {self.__rows.line_num} has {len(row)} values for {wanted} field names")
        if names is not None:
            for at, name in enumerate(names):
                made[name] = row[at] if at < len(row) else self.__filled(name)
        return made

    @inner
    def __filled(self, name: str) -> str:
        rest = self.__rest
        if rest is None:
            text = f"line {self.__rows.line_num} has no value for {name!r}"
            raise Error(f'{text}: give `DictReader` the text to put there, `restval=""`')
        return rest


def DictReader(
    f: Iterable[str],
    fieldnames: None = None,
    *,
    restval: str | None = None,
    dialect: str | Dialect | None = None,
    delimiter: str | None = None,
    doublequote: bool | None = None,
    escapechar: str | None = None,
    lineterminator: str | None = None,
    quotechar: str | None = None,
    quoting: int | None = None,
    skipinitialspace: bool | None = None,
    strict: bool | None = None,
) -> DictRows:
    form = made_dialect(
        dialect, delimiter, doublequote, escapechar, lineterminator, quotechar, quoting, skipinitialspace, strict
    )
    return DictRows(Reader(each_line(f), form), None, restval)


def DictReader__fieldnames(
    f: Iterable[str],
    fieldnames: Iterable[str],
    *,
    restval: str | None = None,
    dialect: str | Dialect | None = None,
    delimiter: str | None = None,
    doublequote: bool | None = None,
    escapechar: str | None = None,
    lineterminator: str | None = None,
    quotechar: str | None = None,
    quoting: int | None = None,
    skipinitialspace: bool | None = None,
    strict: bool | None = None,
) -> DictRows:
    form = made_dialect(
        dialect, delimiter, doublequote, escapechar, lineterminator, quotechar, quoting, skipinitialspace, strict
    )
    return DictRows(Reader(each_line(f), form), list(fieldnames), restval)


def DictReader__2(
    f: Iterable[str],
    fieldnames: Iterable[str],
    *,
    restval: str | None = None,
    dialect: str | Dialect | None = None,
    delimiter: str | None = None,
    doublequote: bool | None = None,
    escapechar: str | None = None,
    lineterminator: str | None = None,
    quotechar: str | None = None,
    quoting: int | None = None,
    skipinitialspace: bool | None = None,
    strict: bool | None = None,
) -> DictRows:
    form = made_dialect(
        dialect, delimiter, doublequote, escapechar, lineterminator, quotechar, quoting, skipinitialspace, strict
    )
    return DictRows(Reader(each_line(f), form), list(fieldnames), restval)


@holds
class Writer[F]:
    def __init__(self, file: Raw[F], form: Dialect) -> None:
        self.__file: Raw[F] = file
        self.__form: Dialect = form
        self.__marks: Marks = Marks(form)
        self.__escape: str = form.escapechar or ""
        self.__quote: str = form.quotechar or ""
        self.__ends_oddly: bool = form.lineterminator.strip("\r\n") != ""
        self.__fields: int = 0

    @property
    def dialect(self) -> Dialect:
        return self.__form

    def writerow[T](self: inout[Self], row: Iterable[T]) -> int:
        made = TextMaker()
        self.__fields = 0
        quoting = self.__form.quoting
        for one in row:
            is_number = isinstance(one, (int, float))
            quotes = quoting == QUOTE_ALL or quoting == QUOTE_NONNUMERIC and not is_number
            self.__add(made, "" if one is None else str(one), quotes)
        if self.__fields == 1 and made.size == 0:
            if quoting == QUOTE_NONE:
                raise Error("single empty field record must be quoted")
            self.__fields = 0
            self.__add(made, "", True)
        made.add(self.__form.lineterminator)
        return raw_at(self.__file, 0).write(made.whole())

    def writerows[T, R: Iterable[T]](self: inout[Self], rows: Iterable[R]) -> None:
        for row in rows:
            self.writerow(row)

    @inner
    def __add(self: inout[Self], made: inout[TextMaker], text: str, quotes: bool) -> None:
        if self.__fields > 0:
            made.add(self.__form.delimiter)
        self.__fields += 1
        special = self.__next_special(text, 0)
        if special == raw_text_bytes(text):
            if quotes:
                made.add(self.__quote)
            made.add(text)
            if quotes:
                made.add(self.__quote)
            return
        inside = TextMaker()
        needs_quotes = self.__escape_into(inside, text, special)
        quote = self.__quote if quotes or needs_quotes else ""
        made.add(quote)
        made.add(inside.whole())
        made.add(quote)

    @inner
    def __next_special(self, text: str, start: int) -> int:
        marks = self.__marks
        delimiter, quote, escape = marks.delimiter, first_byte(self.__quote), marks.escape
        size = raw_text_bytes(text)
        at = start
        while at < size:
            byte = raw_text_byte(text, at)
            if byte == delimiter or byte == quote or byte == escape or byte == 10 or byte == 13:
                return at
            if self.__ends_oddly and byte & 192 != 128:
                if bytes_text(text, at, at + letter_bytes(text, at)) in self.__form.lineterminator:
                    return at
            at += 1
        return size

    @inner
    def __escape_into(self, inside: inout[TextMaker], text: str, first: int) -> bool:
        form = self.__form
        needs_quotes = False
        at = first
        inside.add(bytes_text(text, 0, first))
        while at < raw_text_bytes(text):
            end = at + letter_bytes(text, at)
            char = bytes_text(text, at, end)
            is_quote = char == self.__quote
            if is_quote or char == form.delimiter or char == self.__escape or char in "\r\n" or char in form.lineterminator:
                if form.quoting == QUOTE_NONE or char == self.__escape or is_quote and not form.doublequote:
                    if self.__escape == "":
                        raise Error("need to escape, but no escapechar set")
                    inside.add(self.__escape)
                else:
                    needs_quotes = True
                    inside.add(char if is_quote else "")
            at = self.__next_special(text, end)
            inside.add(char)
            inside.add(bytes_text(text, end, at))
        return needs_quotes


def writer[F](
    csvfile: inout[F],
    dialect: str | Dialect | None = None,
    *,
    delimiter: str | None = None,
    doublequote: bool | None = None,
    escapechar: str | None = None,
    lineterminator: str | None = None,
    quotechar: str | None = None,
    quoting: int | None = None,
    skipinitialspace: bool | None = None,
    strict: bool | None = None,
) -> Writer[F]:
    form = made_dialect(
        dialect, delimiter, doublequote, escapechar, lineterminator, quotechar, quoting, skipinitialspace, strict
    )
    return Writer(raw_spot(csvfile), form)


@holds
class DictLines[F]:
    def __init__(self, lines: own[Writer[F]], names: own[list[str]], restval: str, ignores: bool) -> None:
        self.__lines: Writer[F] = lines
        self.__names: list[str] = names
        self.__rest: str = restval
        self.__ignores: bool = ignores
        self.__places: dict[str, int] = {name: at for at, name in enumerate(self.__names)}

    @property
    def fieldnames(self) -> list[str]:
        return raw_copy(self.__names)

    def writeheader(self: inout[Self]) -> int:
        return self.__lines.writerow(self.__names)

    def writerow[M](self: inout[Self], rowdict: M) -> int:
        row = [self.__rest] * len(self.__names)
        wrong: list[str] = []
        for name, value in rowdict.items():
            at = self.__places.get(name, -1)
            if at >= 0:
                row[at] = "" if value is None else str(value)
            else:
                wrong.append(repr(name))
        if len(wrong) > 0 and not self.__ignores:
            raise ValueError("dict contains fields not in fieldnames: " + ", ".join(wrong))
        return self.__lines.writerow(row)

    def writerows[M](self: inout[Self], rowdicts: Iterable[M]) -> None:
        for row in rowdicts:
            self.writerow(row)


def DictWriter[F](
    f: inout[F],
    fieldnames: Iterable[str],
    restval: str = "",
    extrasaction: str = "raise",
    dialect: str | Dialect | None = None,
    *,
    delimiter: str | None = None,
    doublequote: bool | None = None,
    escapechar: str | None = None,
    lineterminator: str | None = None,
    quotechar: str | None = None,
    quoting: int | None = None,
    skipinitialspace: bool | None = None,
    strict: bool | None = None,
) -> DictLines[F]:
    action = extrasaction.lower()
    if action not in ("raise", "ignore"):
        raise ValueError(f"extrasaction ({action}) must be 'raise' or 'ignore'")
    form = made_dialect(
        dialect, delimiter, doublequote, escapechar, lineterminator, quotechar, quoting, skipinitialspace, strict
    )
    return DictLines(Writer(raw_spot(f), form), list(fieldnames), restval, action == "ignore")
