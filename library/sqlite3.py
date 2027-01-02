from collections.abc import Iterable, Iterator
from typing import Literal, NoReturn, Self

from _sqlite_codes import (
    CODES, SQLITE_ERROR, SQLITE_INTERNAL, SQLITE_PERM, SQLITE_ABORT, SQLITE_BUSY, SQLITE_LOCKED, SQLITE_NOMEM,
    SQLITE_READONLY, SQLITE_INTERRUPT, SQLITE_IOERR, SQLITE_CORRUPT, SQLITE_NOTFOUND, SQLITE_FULL,
    SQLITE_CANTOPEN, SQLITE_PROTOCOL, SQLITE_EMPTY, SQLITE_SCHEMA, SQLITE_TOOBIG, SQLITE_CONSTRAINT,
    SQLITE_MISMATCH, SQLITE_MISUSE, SQLITE_NOLFS, SQLITE_AUTH, SQLITE_FORMAT, SQLITE_RANGE, SQLITE_NOTADB,
    SQLITE_NOTICE, SQLITE_WARNING, SQLITE_ROW, SQLITE_DONE, SQLITE_OK_LOAD_PERMANENTLY,
    SQLITE_ERROR_MISSING_COLLSEQ, SQLITE_BUSY_RECOVERY, SQLITE_LOCKED_SHAREDCACHE, SQLITE_READONLY_RECOVERY,
    SQLITE_IOERR_READ, SQLITE_CORRUPT_VTAB, SQLITE_CANTOPEN_NOTEMPDIR, SQLITE_CONSTRAINT_CHECK,
    SQLITE_AUTH_USER, SQLITE_NOTICE_RECOVER_WAL, SQLITE_WARNING_AUTOINDEX, SQLITE_OK_SYMLINK,
    SQLITE_ERROR_RETRY, SQLITE_ABORT_ROLLBACK, SQLITE_BUSY_SNAPSHOT, SQLITE_LOCKED_VTAB,
    SQLITE_READONLY_CANTLOCK, SQLITE_IOERR_SHORT_READ, SQLITE_CORRUPT_SEQUENCE, SQLITE_CANTOPEN_ISDIR,
    SQLITE_CONSTRAINT_COMMITHOOK, SQLITE_NOTICE_RECOVER_ROLLBACK, SQLITE_ERROR_SNAPSHOT, SQLITE_BUSY_TIMEOUT,
    SQLITE_READONLY_ROLLBACK, SQLITE_IOERR_WRITE, SQLITE_CORRUPT_INDEX, SQLITE_CANTOPEN_FULLPATH,
    SQLITE_CONSTRAINT_FOREIGNKEY, SQLITE_READONLY_DBMOVED, SQLITE_IOERR_FSYNC, SQLITE_CANTOPEN_CONVPATH,
    SQLITE_CONSTRAINT_FUNCTION, SQLITE_READONLY_CANTINIT, SQLITE_IOERR_DIR_FSYNC, SQLITE_CANTOPEN_DIRTYWAL,
    SQLITE_CONSTRAINT_NOTNULL, SQLITE_READONLY_DIRECTORY, SQLITE_IOERR_TRUNCATE, SQLITE_CANTOPEN_SYMLINK,
    SQLITE_CONSTRAINT_PRIMARYKEY, SQLITE_IOERR_FSTAT, SQLITE_CONSTRAINT_TRIGGER, SQLITE_IOERR_UNLOCK,
    SQLITE_CONSTRAINT_UNIQUE, SQLITE_IOERR_RDLOCK, SQLITE_CONSTRAINT_VTAB, SQLITE_IOERR_DELETE,
    SQLITE_CONSTRAINT_ROWID, SQLITE_IOERR_BLOCKED, SQLITE_CONSTRAINT_PINNED, SQLITE_IOERR_NOMEM,
    SQLITE_IOERR_ACCESS, SQLITE_IOERR_CHECKRESERVEDLOCK, SQLITE_IOERR_LOCK, SQLITE_IOERR_CLOSE,
    SQLITE_IOERR_DIR_CLOSE, SQLITE_IOERR_SHMOPEN, SQLITE_IOERR_SHMSIZE, SQLITE_IOERR_SHMLOCK,
    SQLITE_IOERR_SHMMAP, SQLITE_IOERR_SEEK, SQLITE_IOERR_DELETE_NOENT, SQLITE_IOERR_MMAP,
    SQLITE_IOERR_GETTEMPPATH, SQLITE_IOERR_CONVPATH, SQLITE_IOERR_VNODE, SQLITE_IOERR_AUTH,
    SQLITE_IOERR_BEGIN_ATOMIC, SQLITE_IOERR_COMMIT_ATOMIC, SQLITE_IOERR_ROLLBACK_ATOMIC, SQLITE_IOERR_DATA,
    SQLITE_IOERR_CORRUPTFS,
)
from typethon import borrow, inout, own

__all__ = [
    "Connection", "Cursor", "DataError", "DatabaseError", "Error", "IntegrityError", "InterfaceError",
    "InternalError", "NotSupportedError", "OperationalError", "PARSE_COLNAMES", "PARSE_DECLTYPES",
    "ProgrammingError", "Row", "SQLITE_ABORT", "SQLITE_ABORT_ROLLBACK", "SQLITE_AUTH", "SQLITE_AUTH_USER",
    "SQLITE_BUSY", "SQLITE_BUSY_RECOVERY", "SQLITE_BUSY_SNAPSHOT", "SQLITE_BUSY_TIMEOUT", "SQLITE_CANTOPEN",
    "SQLITE_CANTOPEN_CONVPATH", "SQLITE_CANTOPEN_DIRTYWAL", "SQLITE_CANTOPEN_FULLPATH",
    "SQLITE_CANTOPEN_ISDIR", "SQLITE_CANTOPEN_NOTEMPDIR", "SQLITE_CANTOPEN_SYMLINK", "SQLITE_CONSTRAINT",
    "SQLITE_CONSTRAINT_CHECK", "SQLITE_CONSTRAINT_COMMITHOOK", "SQLITE_CONSTRAINT_FOREIGNKEY",
    "SQLITE_CONSTRAINT_FUNCTION", "SQLITE_CONSTRAINT_NOTNULL", "SQLITE_CONSTRAINT_PINNED",
    "SQLITE_CONSTRAINT_PRIMARYKEY", "SQLITE_CONSTRAINT_ROWID", "SQLITE_CONSTRAINT_TRIGGER",
    "SQLITE_CONSTRAINT_UNIQUE", "SQLITE_CONSTRAINT_VTAB", "SQLITE_CORRUPT", "SQLITE_CORRUPT_INDEX",
    "SQLITE_CORRUPT_SEQUENCE", "SQLITE_CORRUPT_VTAB", "SQLITE_DONE", "SQLITE_EMPTY", "SQLITE_ERROR",
    "SQLITE_ERROR_MISSING_COLLSEQ", "SQLITE_ERROR_RETRY", "SQLITE_ERROR_SNAPSHOT", "SQLITE_FORMAT",
    "SQLITE_FULL", "SQLITE_INTERNAL", "SQLITE_INTERRUPT", "SQLITE_IOERR", "SQLITE_IOERR_ACCESS",
    "SQLITE_IOERR_AUTH", "SQLITE_IOERR_BEGIN_ATOMIC", "SQLITE_IOERR_BLOCKED",
    "SQLITE_IOERR_CHECKRESERVEDLOCK", "SQLITE_IOERR_CLOSE", "SQLITE_IOERR_COMMIT_ATOMIC",
    "SQLITE_IOERR_CONVPATH", "SQLITE_IOERR_CORRUPTFS", "SQLITE_IOERR_DATA", "SQLITE_IOERR_DELETE",
    "SQLITE_IOERR_DELETE_NOENT", "SQLITE_IOERR_DIR_CLOSE", "SQLITE_IOERR_DIR_FSYNC", "SQLITE_IOERR_FSTAT",
    "SQLITE_IOERR_FSYNC", "SQLITE_IOERR_GETTEMPPATH", "SQLITE_IOERR_LOCK", "SQLITE_IOERR_MMAP",
    "SQLITE_IOERR_NOMEM", "SQLITE_IOERR_RDLOCK", "SQLITE_IOERR_READ", "SQLITE_IOERR_ROLLBACK_ATOMIC",
    "SQLITE_IOERR_SEEK", "SQLITE_IOERR_SHMLOCK", "SQLITE_IOERR_SHMMAP", "SQLITE_IOERR_SHMOPEN",
    "SQLITE_IOERR_SHMSIZE", "SQLITE_IOERR_SHORT_READ", "SQLITE_IOERR_TRUNCATE", "SQLITE_IOERR_UNLOCK",
    "SQLITE_IOERR_VNODE", "SQLITE_IOERR_WRITE", "SQLITE_LOCKED", "SQLITE_LOCKED_SHAREDCACHE",
    "SQLITE_LOCKED_VTAB", "SQLITE_MISMATCH", "SQLITE_MISUSE", "SQLITE_NOLFS", "SQLITE_NOMEM", "SQLITE_NOTADB",
    "SQLITE_NOTFOUND", "SQLITE_NOTICE", "SQLITE_NOTICE_RECOVER_ROLLBACK", "SQLITE_NOTICE_RECOVER_WAL",
    "SQLITE_OK_LOAD_PERMANENTLY", "SQLITE_OK_SYMLINK", "SQLITE_PERM", "SQLITE_PROTOCOL", "SQLITE_RANGE",
    "SQLITE_READONLY", "SQLITE_READONLY_CANTINIT", "SQLITE_READONLY_CANTLOCK", "SQLITE_READONLY_DBMOVED",
    "SQLITE_READONLY_DIRECTORY", "SQLITE_READONLY_RECOVERY", "SQLITE_READONLY_ROLLBACK", "SQLITE_ROW",
    "SQLITE_SCHEMA", "SQLITE_TOOBIG", "SQLITE_WARNING", "SQLITE_WARNING_AUTOINDEX", "Warning", "apilevel",
    "connect", "paramstyle", "sqlite_version", "sqlite_version_info", "threadsafety",
]
__lacks__ = {
    "Binary": "pass the `bytes` itself",
    "Blob": "read the column as `bytes`",
    "Date": "store the text `d.isoformat()`",
    "Time": "store the text `t.isoformat()`",
    "Timestamp": "store the text `t.isoformat(' ')`",
    "adapt": "write the value as a text or a number",
    "complete_statement": "pass the statement to `execute`, which raises `OperationalError` for a part of one",
    "register_adapter": "write the value as a text or a number where it is passed",
    "register_converter": "make the value from the text or number where the row is read",
}

PARSE_DECLTYPES = 1
PARSE_COLNAMES = 2
apilevel = "2.0"
paramstyle = "qmark"
threadsafety = 1

ERRCODE, EXTENDED, SETTLED, CHANGED, CHANGES, LAST_ROW = 0, 1, 2, 3, 4, 5
COLUMNS, MARKS, READS_ONLY, TAIL = 0, 1, 2, 3
WHOLE, REAL, TEXT, BYTES, NULL, BROKEN = 1, 2, 3, 4, 5, 6
KINDS = ["", "int", "float", "str", "bytes", "None", "str"]
ROW, DONE = 100, 101
LONGEST = 1000000000
MOST_IDLE = 128
CHANGING = ("insert", "update", "delete", "replace")


def sqlite_told_version() -> str: ...


def sqlite_open(path: str, flags: int, patience: int) -> int: ...


def sqlite_close(base: int) -> None: ...


def sqlite_number(base: int, which: int) -> int: ...


def sqlite_said(base: int) -> str: ...


def sqlite_prepare(base: int, sql: str, start: int) -> int: ...


def sqlite_shape(statement: int, which: int) -> int: ...


def sqlite_bind_int(statement: int, at: int, value: int) -> int: ...


def sqlite_bind_float(statement: int, at: int, value: float) -> int: ...


def sqlite_bind_text(statement: int, at: int, value: str, is_text: bool) -> int: ...


def sqlite_bind_none(statement: int, at: int) -> int: ...


def sqlite_bound_name(statement: int, at: int) -> str: ...


def sqlite_step(statement: int) -> int: ...


def sqlite_reset(statement: int) -> None: ...


def sqlite_end(statement: int) -> None: ...


def sqlite_kind(statement: int, column: int) -> int: ...


def sqlite_int(statement: int, column: int) -> int: ...


def sqlite_float(statement: int, column: int) -> float: ...


def sqlite_text(statement: int, column: int) -> str: ...


def sqlite_bytes(statement: int, column: int) -> str: ...


def sqlite_name(statement: int, column: int) -> str: ...


def sqlite_copy(source: int, into: int) -> bool: ...


sqlite_version = sqlite_told_version()
sqlite_version_info = tuple([int(part) for part in sqlite_version.split(".") if part])


class Warning(Exception):
    pass


class Error(Exception):
    sqlite_errorcode: int
    sqlite_errorname: str

    def __init__(self, message: str = "", _code: int = 0) -> None:
        super().__init__(message)
        self.sqlite_errorcode = _code
        self.sqlite_errorname = name_of(_code) if _code else ""


class InterfaceError(Error):
    pass


class DatabaseError(Error):
    pass


class DataError(DatabaseError):
    pass


class OperationalError(DatabaseError):
    pass


class IntegrityError(DatabaseError):
    pass


class InternalError(DatabaseError):
    pass


class ProgrammingError(DatabaseError):
    pass


class NotSupportedError(DatabaseError):
    pass


def name_of(code: int) -> str:
    start = CODES.find(f"\n{code} ")
    if start < 0:
        return name_of(code & 255) if code > 255 else "unknown"
    return CODES[start + 1 : CODES.find("\n", start + 1)].split(" ")[1]


def fail(base: int) -> NoReturn:
    said = sqlite_said(base)
    code = sqlite_number(base, EXTENDED)
    kind = sqlite_number(base, ERRCODE) & 255
    if kind == SQLITE_NOMEM:
        raise MemoryError()
    if kind in (SQLITE_INTERNAL, SQLITE_NOTFOUND):
        raise InternalError(said, code)
    if kind <= SQLITE_SCHEMA and kind != SQLITE_CORRUPT:
        raise OperationalError(said, code)
    if kind == SQLITE_TOOBIG:
        raise DataError(said, code)
    if kind in (SQLITE_CONSTRAINT, SQLITE_MISMATCH):
        raise IntegrityError(said, code)
    if kind in (SQLITE_MISUSE, SQLITE_RANGE):
        raise InterfaceError(said, code)
    raise DatabaseError(said, code)


def run(base: int, sql: str) -> None:
    statement = sqlite_prepare(base, sql, 0)
    if statement == 0:
        fail(base)
    code = sqlite_step(statement)
    sqlite_end(statement)
    if code != DONE:
        fail(base)


def skipped(sql: str, start: int) -> int:
    at = start
    size = raw_text_bytes(sql)
    while at < size:
        byte = raw_text_byte(sql, at)
        after = raw_text_byte(sql, at + 1) if at + 1 < size else 0
        if byte == 45 and after == 45:
            while at < size and raw_text_byte(sql, at) != 10:
                at += 1
        elif byte == 47 and after == 42:
            at += 2
            while at + 1 < size and not (raw_text_byte(sql, at) == 42 and raw_text_byte(sql, at + 1) == 47):
                at += 1
            at = min(at + 2, size)
        elif byte == 32 or 9 <= byte <= 13:
            at += 1
        else:
            return at
    return size


def changes_rows(sql: str) -> bool:
    start = skipped(sql, 0)
    return bytes_cut(sql, start, min(7, raw_text_bytes(sql) - start), 1).lower().startswith(CHANGING)


def prepared(base: int, sql: str) -> int:
    if raw_text_bytes(sql) > LONGEST:
        raise DataError("query string is too large")
    if "\0" in sql:
        raise ProgrammingError("the query contains a null character")
    statement = sqlite_prepare(base, sql, 0)
    if statement == 0:
        fail(base)
    if sqlite_shape(statement, COLUMNS) >= 0 and skipped(sql, sqlite_shape(statement, TAIL)) < raw_text_bytes(sql):
        sqlite_end(statement)
        raise ProgrammingError("You can only execute one statement at a time.")
    return statement


class Given:
    def __init__(self, base: int, statement: int) -> None:
        self.base: int = base
        self.statement: int = statement
        self.need: int = sqlite_shape(statement, MARKS)
        self.at: int = 0
        self.is_inside: bool = False
        self.seen: list[int] = []

    def enter(self: inout[Self], kind: str) -> None:
        if self.is_inside:
            self.unsupported(kind)
        self.is_inside = True

    def unsupported(self, kind: str) -> NoReturn:
        raise ProgrammingError(f"Error binding parameter {self.at}: type '{kind}' is not supported")

    def counted(self, count: int) -> None:
        if count != self.need:
            raise ProgrammingError(
                f"Incorrect number of bindings supplied. The current statement uses {self.need}, "
                f"and there are {count} supplied."
            )

    def nameless(self: inout[Self], at: int) -> None:
        self.at = at
        name = sqlite_bound_name(self.statement, at)
        if name and not name.startswith("?"):
            raise ProgrammingError(
                f"Binding {at} ('{name}') is a named parameter, but you supplied a sequence "
                "which requires nameless (qmark) placeholders."
            )

    def name(self: inout[Self], at: int) -> str:
        self.at = at
        name = sqlite_bound_name(self.statement, at)
        if not name:
            raise ProgrammingError(f"Binding {at} has no name, but you supplied a dictionary (which has only names).")
        return name[1:]

    def lacks(self, name: str) -> NoReturn:
        raise ProgrammingError(f"You did not supply a value for binding parameter :{name}.")

    @inner
    def bound(self, code: int) -> None:
        if code != 0:
            fail(self.base)

    @inner
    def must_be_inside(self) -> None:
        if not self.is_inside:
            raise ProgrammingError("parameters are of unsupported type")

    def on_none(self: inout[Self]) -> None:
        self.must_be_inside()
        if 0 < self.at <= self.need:
            self.bound(sqlite_bind_none(self.statement, self.at))

    def on_bool(self: inout[Self], value: bool) -> None:
        self.on_int(int(value))

    def on_int(self: inout[Self], value: int) -> None:
        self.must_be_inside()
        if 0 < self.at <= self.need:
            self.bound(sqlite_bind_int(self.statement, self.at, value))

    def on_float(self: inout[Self], value: float) -> None:
        self.must_be_inside()
        if 0 < self.at <= self.need:
            self.bound(sqlite_bind_float(self.statement, self.at, value))

    def on_str(self: inout[Self], value: str) -> None:
        if not self.is_inside:
            self.on_list(list(value))
        elif 0 < self.at <= self.need:
            self.bound(sqlite_bind_text(self.statement, self.at, value, True))

    def put_bytes(self: inout[Self], value: bytes) -> None:
        if not self.is_inside:
            self.on_list(list(value))
        elif 0 < self.at <= self.need:
            self.bound(sqlite_bind_text(self.statement, self.at, value.held, False))

    def each[L](self: inout[Self], items: L, kind: str) -> None:
        self.enter(kind)
        self.counted(len(items))
        at = 0
        for item in items:
            at += 1
            self.nameless(at)
            raw_visit(self, item)

    def on_list[L](self: inout[Self], items: L) -> None:
        self.each(items, "list")

    def on_tuple[L](self: inout[Self], items: L) -> None:
        self.each(items, "tuple")

    def on_parts(self: inout[Self]) -> None:
        self.enter("tuple")

    def on_part(self: inout[Self], at: int) -> None:
        self.at = at + 1
        if at < self.need:
            self.nameless(at + 1)

    def on_parts_end(self: inout[Self], count: int) -> None:
        self.counted(count)

    def on_dict[D](self: inout[Self], table: D) -> None:
        self.enter("dict")
        for at in range(1, self.need + 1):
            name = self.name(at)
            if name not in table:
                self.lacks(name)
            raw_visit(self, table[name])

    def on_keys(self: inout[Self], order: str) -> str:
        self.enter("dict")
        return order

    def on_key(self: inout[Self], order: str, key: str) -> None:
        found = 0
        for at in range(1, self.need + 1):
            if self.name(at) == key:
                found = at
                self.seen.append(at)
        self.at = found

    def on_keys_end(self: inout[Self], order: str) -> None:
        for at in range(1, self.need + 1):
            if at not in self.seen:
                self.lacks(self.name(at))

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
            kept = value.read()
            if isinstance(kept, KeptAs[bytes]):
                self.put_bytes(kept.item)
            else:
                self.unsupported(kept.name())
        else:
            self.on_tuple(value)

    def on_other[T](self: inout[Self], value: T) -> None:
        if isinstance(value, bytes):
            self.put_bytes(value)
        elif isinstance(value, bytearray):
            self.put_bytes(bytes_seen(value))
        else:
            raw_lacks(
                "`{}` is no value that SQLite stores",
                "write it as a text or a number, as in `when.isoformat()` or `str(price)`",
                value,
            )


@handle
class Columns:
    def __init__(self, names: own[list[str]], is_named: bool) -> None:
        self.names: list[str] = names
        self.is_named: bool = is_named


@handle
class Row:
    def __init__(self, cells: own[list[Any]], columns: Columns) -> None:
        self.__cells: list[Any] = cells
        self.__columns: Columns = columns

    def __len__(self) -> int:
        return len(self.__cells)

    def __getitem__(self, key: int | str) -> borrow[Any]:
        if isinstance(key, int):
            at = key + len(self.__cells) if key < 0 else key
            if at < 0 or at >= len(self.__cells):
                raise IndexError("tuple index out of range")
            return self.__cells[at]
        if not self.__columns.is_named:
            raise TypeError("tuple indices must be integers or slices, not str")
        lowered = key.lower()
        for at, name in enumerate(self.__columns.names):
            if name == key or (name.isascii() and key.isascii() and name.lower() == lowered):
                return self.__cells[at]
        raise IndexError("No item with that key")

    def __iter__(self) -> Iterator[Any]:
        for cell in self.__cells:
            yield cell

    @inner
    def as_table(self) -> dict[str, Any]:
        names = self.keys()
        return {names[at]: raw_copy(cell) for at, cell in enumerate(self.__cells)}

    def keys(self) -> list[str]:
        if not self.__columns.is_named:
            raise AttributeError("'tuple' object has no attribute 'keys'")
        return list(self.__columns.names)

    def __eq__(self, other: Row) -> bool:
        if self.__columns.is_named and self.__columns.names != other.__columns.names:
            return False
        return self.__cells == other.__cells

    def __repr__(self) -> str:
        if self.__columns.is_named:
            return "<sqlite3.Row object>"
        return repr(tuple(self.__cells))


class Reader:
    def __init__(self, statement: int, columns: Columns) -> None:
        self.statement: int = statement
        self.columns: Columns = columns
        self.count: int = sqlite_shape(statement, COLUMNS)
        self.at: int = 0

    def kind(self) -> int:
        kind = sqlite_kind(self.statement, self.at)
        if kind == BROKEN:
            name = sqlite_name(self.statement, self.at)
            text = sqlite_text(self.statement, self.at)
            raise OperationalError(f"Could not decode to UTF-8 column '{name}' with text '{text}'")
        return kind

    def sees(self, kind: str) -> bool:
        return KINDS[self.kind()] == kind

    def must(self, wanted: int, said: str) -> None:
        kind = self.kind()
        if kind != wanted:
            name = sqlite_name(self.statement, self.at)
            raise DataError(f"column {self.at} ({name}) holds {KINDS[kind]}, but the row type says {said}")

    def take_none(self) -> None:
        self.must(NULL, "None")

    def take_bool(self) -> bool:
        self.must(0, "bool, which SQLite stores as an int")
        return False

    def take_int(self) -> int:
        self.must(WHOLE, "int")
        return sqlite_int(self.statement, self.at)

    def take_float(self) -> float:
        self.must(REAL, "float")
        return sqlite_float(self.statement, self.at)

    def take_str(self) -> str:
        self.must(TEXT, "str")
        return sqlite_text(self.statement, self.at)

    def take_bytes(self) -> bytes:
        self.must(BYTES, "bytes")
        return bytes(sqlite_bytes(self.statement, self.at))

    def take_Any(self) -> Any:
        kind = self.kind()
        if kind == WHOLE:
            return Any(sqlite_int(self.statement, self.at))
        if kind == REAL:
            return Any(sqlite_float(self.statement, self.at))
        if kind == TEXT:
            return Any(sqlite_text(self.statement, self.at))
        return Any(None) if kind == NULL else any_whole(bytes(sqlite_bytes(self.statement, self.at)))

    def take_tuple[P](self: inout[Self]) -> tuple[P, ...]:
        cells: list[P] = []
        for at in range(self.count):
            self.at = at
            cells.append(raw_take_as(self, cells))
        return tuple(cells)

    def take_Row(self: inout[Self]) -> Row:
        cells: list[Any] = []
        for at in range(self.count):
            self.at = at
            cells.append(self.take_Any())
        return Row(cells, self.columns)

    def take_part(self: inout[Self], at: int) -> None:
        self.at = at
        if at >= self.count:
            self.wrong_count(at + 1)

    def take_parts_end(self) -> None:
        if self.at + 1 != self.count:
            self.wrong_count(self.at + 1)

    def wrong_count(self, count: int) -> NoReturn:
        raise DataError(f"the query gives {self.count} columns, but the row type has {count}")


class Link:
    def __init__(self, base: int, begin: str | None) -> None:
        self.base: int = base
        self.begin: str | None = begin
        self.is_named: bool = False
        self.idle: dict[str, int] = {}

    def taken(self: inout[Self], sql: str) -> int:
        statement = self.idle.pop(sql, 0)
        return statement if statement != 0 else prepared(self.base, sql)

    def given_back(self: inout[Self], sql: str, statement: int) -> None:
        if self.base == 0 or sql in self.idle:
            sqlite_end(statement)
            return
        if len(self.idle) >= MOST_IDLE:
            oldest = next(iter(self.idle))
            sqlite_end(self.idle.pop(oldest))
        sqlite_reset(statement)
        self.idle[sql] = statement

    def must_be_open(self) -> int:
        if self.base == 0:
            raise ProgrammingError("Cannot operate on a closed database.")
        return self.base

    def settle(self, how: str) -> None:
        base = self.must_be_open()
        if sqlite_number(base, SETTLED) == 0:
            run(base, how)

    def close(self: inout[Self]) -> None:
        for statement in self.idle.values():
            sqlite_end(statement)
        self.idle.clear()
        base, self.base = self.base, 0
        if base != 0:
            sqlite_close(base)

    def __del__(self: inout[Self]) -> None:
        self.close()


class Run:
    def __init__(self, link: Cell[Link]) -> None:
        self.link: Cell[Link] = link
        self.statement: int = 0
        self.sql: str = ""
        self.columns: Columns = Columns([], False)
        self.is_closed: bool = False
        self.is_changing: bool = False
        self.rowcount: int = -1
        self.lastrowid: int | None = None

    def must_be_open(self) -> int:
        if self.is_closed:
            raise ProgrammingError("Cannot operate on a closed cursor.")
        return self.link.at().must_be_open()

    def end(self: inout[Self]) -> None:
        statement, self.statement = self.statement, 0
        if statement != 0:
            self.link.at().given_back(self.sql, statement)

    def start(self: inout[Self], sql: str, is_many: bool) -> bool:
        base = self.must_be_open()
        self.end()
        self.rowcount = -1
        self.columns = Columns([], False)
        statement = self.link.at().taken(sql)
        self.statement, self.sql = statement, sql
        if sqlite_shape(statement, COLUMNS) < 0:
            self.end()
            return False
        if is_many and sqlite_shape(statement, READS_ONLY) != 0:
            self.end()
            raise ProgrammingError("executemany() can only execute DML statements.")
        self.is_changing = changes_rows(sql)
        self.rowcount = 0 if self.is_changing else -1
        begin = self.link.at().begin
        if begin is not None and self.is_changing and sqlite_number(base, SETTLED) != 0:
            run(base, begin)
        return True

    def step(self: inout[Self]) -> bool:
        base = self.link.at().base
        code = sqlite_step(self.statement)
        if code == ROW:
            return True
        if code != DONE:
            self.end()
            fail(base)
        if self.is_changing:
            self.rowcount += sqlite_number(base, CHANGES)
        return False

    def once[P](self: inout[Self], parameters: P) -> bool:
        given = Given(self.link.at().base, self.statement)
        raw_visit(given, parameters)
        return self.step()

    def name_columns(self: inout[Self]) -> None:
        names = [sqlite_name(self.statement, at) for at in range(sqlite_shape(self.statement, COLUMNS))]
        self.columns = Columns(names, self.link.at().is_named)

    def execute[P](self: inout[Self], sql: str, parameters: P) -> None:
        if not self.start(sql, False):
            return
        try:
            has_row = self.once(parameters)
        except BaseException:
            self.end()
            self.rowcount = -1
            raise
        self.name_columns()
        self.lastrowid = sqlite_number(self.link.at().base, LAST_ROW)
        if not has_row:
            self.end()

    def next_row[G](self: inout[Self]) -> G | None:
        self.must_be_open()
        if self.statement == 0:
            return None
        rows: list[G] = []
        reader = Reader(self.statement, self.columns)
        rows.append(raw_take_as(reader, rows))
        if not self.step():
            self.end()
        row: G = rows.pop()
        return row

    def rows[G](self: inout[Self], most: int) -> list[G]:
        rows: list[G] = []
        while most < 0 or len(rows) < most:
            row: G | None = self.next_row()
            if row is None:
                break
            rows.append(row)
        return rows

    def __del__(self: inout[Self]) -> None:
        self.end()


@handle
class Cursor:
    def __init__(self, link: Cell[Link]) -> None:
        self.__link: Cell[Link] = link
        self.__run: Cell[Run] = cell(Run(link))
        self.__size: Cell[int] = cell(1)

    @property
    def connection(self) -> Connection:
        return Connection(self.__link)

    @property
    def rowcount(self) -> int:
        return self.__run.at().rowcount

    @property
    @steady
    def lastrowid(self) -> int | None:
        return self.__run.at().lastrowid

    @property
    def description(self) -> tuple[tuple[str, None, None, None, None, None, None], ...] | None:
        names = self.__run.at().columns.names
        if not names:
            return None
        return tuple([(name, None, None, None, None, None, None) for name in names])

    @property
    def arraysize(self) -> int:
        return self.__size.at()

    @arraysize.setter
    def arraysize(self, value: int) -> None:
        raw_put(self.__size.spot, 0, value)

    def execute(self, sql: str, parameters: tuple[()] = (), /) -> Cursor:
        self.__run.at().execute(sql, [None][:0])
        return self

    def execute__2[P](self, sql: str, parameters: P, /) -> Cursor:
        self.__run.at().execute(sql, parameters)
        return self

    def executemany[P](self, sql: str, seq_of_parameters: Iterable[P], /) -> Cursor:
        run = self.__run.at()
        if not run.start(sql, True):
            return self
        try:
            for parameters in seq_of_parameters:
                while run.once(parameters):
                    pass
                sqlite_reset(run.statement)
        except BaseException:
            run.rowcount = -1
            raise
        finally:
            run.end()
        return self

    def executescript(self, sql_script: str, /) -> Cursor:
        base = self.__run.at().must_be_open()
        if "\0" in sql_script:
            raise ValueError("embedded null character")
        self.__link.at().settle("COMMIT")
        at = 0
        while at < raw_text_bytes(sql_script):
            statement = sqlite_prepare(base, sql_script, at)
            if statement == 0:
                fail(base)
            at = sqlite_shape(statement, TAIL)
            code = DONE
            if sqlite_shape(statement, COLUMNS) >= 0:
                code = sqlite_step(statement)
                while code == ROW:
                    code = sqlite_step(statement)
            sqlite_end(statement)
            if code != DONE:
                fail(base)
        return self

    def fetchone(self) -> Row | None:
        row: Row | None = self.__run.at().next_row()
        return row

    def fetchone__typed[G](self) -> G | None:
        row: G | None = self.__run.at().next_row()
        return row

    def fetchall(self) -> list[Row]:
        rows: list[Row] = self.__run.at().rows(-1)
        return rows

    def fetchall__typed[G](self) -> list[G]:
        rows: list[G] = self.__run.at().rows(-1)
        return rows

    def fetchmany(self, size: int | None = None) -> list[Row]:
        rows: list[Row] = self.__run.at().rows(self.__size.at() if size is None else size)
        return rows

    def fetchmany__typed[G](self, size: int | None = None) -> list[G]:
        rows: list[G] = self.__run.at().rows(self.__size.at() if size is None else size)
        return rows

    def __iter__(self) -> Self:
        return self

    def __next__(self) -> Row:
        row: Row | None = self.__run.at().next_row()
        if row is None:
            raise StopIteration
        return row

    def close(self) -> None:
        self.__link.at().must_be_open()
        run = self.__run.at()
        run.end()
        run.is_closed = True


def begins(level: str | None) -> str | None:
    if level is None:
        return None
    upper = level.upper()
    if upper not in ("", "DEFERRED", "IMMEDIATE", "EXCLUSIVE"):
        raise ValueError("isolation_level string must be '', 'DEFERRED', 'IMMEDIATE', or 'EXCLUSIVE'")
    return f"BEGIN {upper}"


@handle
class Connection:
    def __init__(self, link: Cell[Link]) -> None:
        self.__link: Cell[Link] = link

    @property
    def in_transaction(self) -> bool:
        return sqlite_number(self.__link.at().must_be_open(), SETTLED) == 0

    @property
    def total_changes(self) -> int:
        return sqlite_number(self.__link.at().must_be_open(), CHANGED)

    @property
    def isolation_level(self) -> str | None:
        begin = self.__link.at().begin
        return None if begin is None else begin[6:]

    @isolation_level.setter
    def isolation_level(self, value: str | None) -> None:
        self.__link.at().begin = begins(value)
        if value is None:
            self.__link.at().settle("COMMIT")

    @property
    def row_factory(self) -> None:
        return None

    @row_factory.setter
    def row_factory(self, value: type[Row]) -> None:
        self.__link.at().is_named = True

    def cursor(self) -> Cursor:
        self.__link.at().must_be_open()
        return Cursor(self.__link)

    def execute(self, sql: str, parameters: tuple[()] = (), /) -> Cursor:
        return self.cursor().execute(sql)

    def execute__2[P](self, sql: str, parameters: P, /) -> Cursor:
        return self.cursor().execute__2(sql, parameters)

    def executemany[P](self, sql: str, parameters: Iterable[P], /) -> Cursor:
        return self.cursor().executemany(sql, parameters)

    def executescript(self, sql_script: str, /) -> Cursor:
        return self.cursor().executescript(sql_script)

    def commit(self) -> None:
        self.__link.at().settle("COMMIT")

    def rollback(self) -> None:
        self.__link.at().settle("ROLLBACK")

    def close(self) -> None:
        self.__link.at().close()

    def backup(self, target: Connection) -> None:
        source, into = self.__link.at().must_be_open(), target.__link.at().must_be_open()
        if source == into:
            raise ValueError("target cannot be the same connection instance")
        if not sqlite_copy(source, into):
            fail(into)

    def __enter__(self) -> Self:
        self.__link.at().must_be_open()
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None, trace: object) -> None:
        if kind is not None:
            self.rollback()
            return
        try:
            self.commit()
        except Error:
            self.rollback()
            raise


def busy_millis(seconds: float) -> int:
    if seconds != seconds:
        return 0
    return int(min(max(seconds * 1000.0, 0.0), 2147483647.0))


def connect(
    database: AnyPath,
    timeout: float = 5.0,
    detect_types: Literal[0] = 0,
    isolation_level: str | None = "",
    check_same_thread: bool = True,
    cached_statements: int = 128,
    uri: bool = False,
) -> Connection:
    path = fspath(database)
    if "\0" in path:
        raise ValueError("embedded null byte")
    begin = begins(isolation_level)
    base = sqlite_open(path, 70 if uri else 6, busy_millis(timeout))
    if base == 0:
        raise NotSupportedError("the library of SQLite is not installed on this computer")
    link = cell(Link(base, begin))
    if sqlite_number(base, ERRCODE) != 0:
        fail(base)
    return Connection(link)
