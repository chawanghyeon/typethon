from __future__ import annotations

from collections.abc import Iterator
from typing import NoReturn, Self, TypeVar

from typethon import inout, own

T = TypeVar("T")

QUOTE_MINIMAL = 0
QUOTE_ALL = 1
QUOTE_NONNUMERIC = 2
QUOTE_NONE = 3


class Error(Exception):
    pass


class Dialect:
    def __init__(  # noqa: PLR0913
        self,
        delimiter: str,
        quotechar: str,
        quoting: int,
        doublequote: bool,
        skipinitialspace: bool,
        lineterminator: str,
        strict: bool = False,
    ) -> None:
        if len(delimiter) != 1:
            raise TypeError('"delimiter" must be a 1-character string')
        if len(quotechar) != 1:
            raise TypeError('"quotechar" must be a 1-character string')
        if quoting == QUOTE_NONNUMERIC:
            raise ValueError("typethon does not support QUOTE_NONNUMERIC")
        if quoting < 0 or quoting > 3:
            raise TypeError('bad "quoting" value')
        self.delimiter: str = delimiter
        self.quotechar: str = quotechar
        self.quoting: int = quoting
        self.doublequote: bool = doublequote
        self.skipinitialspace: bool = skipinitialspace
        self.lineterminator: str = lineterminator
        self.strict: bool = strict


def stop(line: str, start: int, d: Dialect) -> int:
    n = len(line)
    i = start
    while i < n and line[i] != d.delimiter and line[i] != "\n" and line[i] != "\r":
        i += 1
    return i


class Rows:
    def __init__(self, dialect: own[Dialect]) -> None:
        self.dialect: Dialect = dialect
        self.rows: list[list[str]] = []
        self.ends: list[int] = []
        self.bad: dict[int, str] = {}
        self.count: int = 0
        self.held: list[str] = []
        self.inside: bool = False

    def quoted(self: inout[Self], line: str, start: int) -> int:
        n = len(line)
        i = start
        mark = start
        while i < n:
            if line[i] != self.dialect.quotechar:
                i += 1
            elif self.dialect.doublequote and i + 1 < n and line[i + 1] == self.dialect.quotechar:
                self.held.append(line[mark : i + 1])
                i += 2
                mark = i
            else:
                end = stop(line, i + 1, self.dialect)
                if self.dialect.strict and self.dialect.doublequote and end > i + 1:
                    reason = f"'{self.dialect.delimiter}' expected after '{self.dialect.quotechar}'"
                    self.refuse(reason)
                    return -1
                self.held.append(line[mark:i])
                self.held.append(line[i + 1 : end])
                self.close()
                return end
        self.held.append(line[mark:n])
        self.inside = True
        return -1

    def refuse(self: inout[Self], reason: str) -> None:
        self.bad[len(self.rows) - 1] = reason
        self.held = []
        self.inside = False

    def close(self: inout[Self]) -> None:
        self.rows[-1].append("".join(self.held))
        self.held = []
        self.inside = False

    def field(self: inout[Self], line: str, start: int) -> int:
        i = start
        while self.dialect.skipinitialspace and i < len(line) and line[i] == " ":
            i += 1
        if i < len(line) and line[i] == self.dialect.quotechar and self.dialect.quoting != QUOTE_NONE:
            return self.quoted(line, i + 1)
        end = stop(line, i, self.dialect)
        self.rows[-1].append(line[i:end])
        return end

    def add(self: inout[Self], line: str) -> None:
        fresh = not self.inside
        if fresh:
            row: list[str] = []
            self.rows.append(row)
            self.ends.append(0)
        self.count += 1
        self.ends[-1] = self.count
        if fresh and line.strip("\r\n") == "":
            return
        i = self.field(line, 0) if fresh else self.quoted(line, 0)
        while 0 <= i < len(line) and line[i] == self.dialect.delimiter:
            i = self.field(line, i + 1)
        if i >= 0 and line[i:].strip("\r\n") != "":
            self.refuse("new-line character seen in unquoted field - do you need to open the file with newline=''?")


def rows_of(lines: list[str], dialect: own[Dialect]) -> Rows:
    rows = Rows(dialect)
    for line in lines:
        rows.add(line)
    if rows.inside and rows.dialect.strict:
        rows.refuse("unexpected end of data")
    elif rows.inside:
        rows.close()
    rows.rows.reverse()
    return rows


class Reader:
    def __init__(self, lines: list[str], dialect: own[Dialect]) -> None:
        self.found: Rows = rows_of(lines, dialect)
        self.at: int = 0
        self.line_num: int = 0

    def more(self) -> bool:
        return len(self.found.rows) > 0

    def following(self: inout[Self]) -> list[str]:
        if len(self.found.rows) == 0:
            raise StopIteration
        row = self.found.rows.pop()
        self.line_num = self.found.ends[self.at]
        self.at += 1
        if self.at - 1 in self.found.bad:
            raise Error(self.found.bad[self.at - 1])
        return row

    def step(self: inout[Self]) -> list[str] | None:
        if len(self.found.rows) == 0:
            return None
        return self.following()

    def __iter__(self: inout[Self]) -> Iterator[list[str]]:
        while self.more():
            yield self.following()


def reader__numbered(  # noqa: PLR0913
    lines: list[str],
    delimiter: str = ",",
    quotechar: str = '"',
    quoting: int = 0,
    doublequote: bool = True,
    skipinitialspace: bool = False,
    strict: bool = False,
) -> Reader:
    return Reader(lines, Dialect(delimiter, quotechar, quoting, doublequote, skipinitialspace, "\r\n", strict))


def reader(  # noqa: PLR0913
    lines: own[list[str]],
    delimiter: str = ",",
    quotechar: str = '"',
    quoting: int = 0,
    doublequote: bool = True,
    skipinitialspace: bool = False,
    strict: bool = False,
) -> Iterator[list[str]]:
    d = Dialect(delimiter, quotechar, quoting, doublequote, skipinitialspace, "\r\n", strict)
    found = Reader(lines, d)
    while found.more():
        yield found.following()


class DictReader:
    def __init__(  # noqa: PLR0913
        self,
        lines: list[str],
        fieldnames: list[str] | None = None,
        restval: str | None = None,
        delimiter: str = ",",
        quotechar: str = '"',
        quoting: int = 0,
        doublequote: bool = True,
        skipinitialspace: bool = False,
        strict: bool = False,
    ) -> None:
        d = Dialect(delimiter, quotechar, quoting, doublequote, skipinitialspace, "\r\n", strict)
        self.reader: Reader = Reader(lines, d)
        self.names: list[str] = []
        self.line_num: int = 0
        self.restval: str | None = restval
        if fieldnames is not None:
            for name in fieldnames:
                self.names.append(name)
        elif self.reader.more():
            for name in self.reader.following():
                self.names.append(name)

    @property
    def fieldnames(self) -> list[str]:
        return [name for name in self.names]

    def header(self: inout[Self]) -> list[str]:
        self.line_num = self.reader.line_num
        return [name for name in self.names]

    def entry(self, row: list[str]) -> dict[str, str]:
        out: dict[str, str] = {}
        count = len(self.names)
        if len(row) > count:
            raise Error(f"a row has {len(row)} values for {count} field names")
        for j in range(count):
            if j < len(row):
                out[self.names[j]] = row[j]
                continue
            fill = self.restval
            if fill is None:
                raise Error(f"a row has {len(row)} values for {count} field names and DictReader has no restval")
            out[self.names[j]] = fill
        return out

    def more(self: inout[Self]) -> bool:
        if self.line_num == 0:
            self.line_num = self.reader.line_num
        for row in self.reader.found.rows:
            if len(row) > 0:
                return True
        if self.reader.more():
            self.reader.following()
            self.line_num = self.reader.line_num
        while self.reader.more():
            self.reader.following()
        return False

    def following(self: inout[Self]) -> dict[str, str]:
        if not self.more():
            raise StopIteration
        row = self.reader.following()
        self.line_num = self.reader.line_num
        while len(row) == 0:
            row = self.reader.following()
        self.line_num = self.reader.line_num
        return self.entry(row)

    def step(self: inout[Self]) -> dict[str, str] | None:
        if not self.more():
            return None
        return self.following()

    def __iter__(self: inout[Self]) -> Iterator[dict[str, str]]:
        while self.more():
            yield self.following()


class Writer:
    def __init__(self, dialect: own[Dialect], fieldnames: list[str], restval: str, ignore_extras: bool) -> None:
        self.dialect: Dialect = dialect
        self.fieldnames: list[str] = [name for name in fieldnames]
        self.restval: str = restval
        self.ignore_extras: bool = ignore_extras

    def __reduce__(self) -> NoReturn:
        raise TypeError("cannot pickle '_csv.writer' object")


def writer(
    delimiter: str = ",",
    quotechar: str = '"',
    quoting: int = 0,
    doublequote: bool = True,
    lineterminator: str = "\r\n",
) -> Writer:
    return Writer(Dialect(delimiter, quotechar, quoting, doublequote, False, lineterminator), [], "", False)


def DictWriter(  # noqa: PLR0913
    fieldnames: list[str],
    delimiter: str = ",",
    quotechar: str = '"',
    quoting: int = 0,
    doublequote: bool = True,
    lineterminator: str = "\r\n",
    restval: str = "",
    extrasaction: str = "raise",
) -> Writer:
    if extrasaction != "raise" and extrasaction != "ignore":
        raise ValueError(f"extrasaction ({extrasaction}) must be 'raise' or 'ignore'")
    dialect = Dialect(delimiter, quotechar, quoting, doublequote, False, lineterminator)
    return Writer(dialect, fieldnames, restval, extrasaction == "ignore")


def has_special(field: str, d: Dialect) -> bool:
    for c in field:
        if c == d.delimiter or c == d.quotechar or c == "\n" or c == "\r" or c in d.lineterminator:
            return True
    return False


def around(field: str, d: Dialect) -> str:
    q = d.quotechar
    if q in field and not d.doublequote:
        raise Error("need to escape, but no escapechar set")
    return q + field.replace(q, q + q) + q


def encode_field(field: str, d: Dialect, lone: bool) -> str:
    if d.quoting == QUOTE_NONE:
        if has_special(field, d):
            raise Error("need to escape, but no escapechar set")
        if lone and field == "":
            raise Error("single empty field record must be quoted")
        return field
    if d.quoting == QUOTE_ALL or (lone and field == "") or has_special(field, d):
        return around(field, d)
    return field


def writer__row(w: Writer, items: list[str]) -> str:
    out: list[str] = []
    for item in items:
        out.append(encode_field(item, w.dialect, len(items) == 1))
    return w.dialect.delimiter.join(out) + w.dialect.lineterminator


def writer__rows(w: Writer, rows: list[list[str]]) -> str:
    out: list[str] = []
    for row in rows:
        out.append(writer__row(w, row))
    return "".join(out)


def writer__header(w: Writer) -> str:
    return writer__row(w, w.fieldnames)


def writer__cell(x: T) -> str:
    return str(x)


def writer__cells(row: list[T]) -> list[str]:
    return [writer__cell(x) for x in row]


def writer__table(rows: list[list[T]]) -> list[list[str]]:
    return [writer__cells(row) for row in rows]


def writer__dict(w: Writer, row: dict[str, T]) -> str:
    if not w.ignore_extras:
        extra = [key for key in row if key not in w.fieldnames]
        if len(extra) > 0:
            raise ValueError("dict contains fields not in fieldnames: " + ", ".join([repr(key) for key in extra]))
    items: list[str] = []
    for name in w.fieldnames:
        if name in row:
            items.append(writer__cell(row[name]))
        else:
            items.append(w.restval)
    return writer__row(w, items)


def writer__dicts(w: Writer, rows: list[dict[str, T]]) -> str:
    out: list[str] = []
    for row in rows:
        out.append(writer__dict(w, row))
    return "".join(out)


__all__ = [
    "QUOTE_ALL",
    "QUOTE_MINIMAL",
    "QUOTE_NONE",
    "QUOTE_NONNUMERIC",
    "DictReader",
    "DictWriter",
    "Error",
    "reader",
    "reader__numbered",
    "writer",
    "writer__cell",
    "writer__cells",
    "writer__dict",
    "writer__dicts",
    "writer__header",
    "writer__row",
    "writer__rows",
    "writer__table",
]
