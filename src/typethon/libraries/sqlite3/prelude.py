from typethon.middle.limits import AS_SYSTEM, Waits
from typethon.middle.natives import Natives, Signatures, native_table
from typethon.middle.types import BOOL, BYTES, FLOAT, INT, NONE, STR, Prim

SQLITE, SQLITE_ANY = "system/sqlite.h", "system/sqlite_any.h"
H = Prim("sqlite")
SIGNATURES: Signatures = {
    "open": ((AS_SYSTEM, FLOAT, STR, BOOL, BOOL), Waits(H)),
    "cursor": ((H,), H),
    "share": ((H,), H),
    "execute": ((H, STR, BYTES, BOOL), Waits(NONE)),
    "later": ((H, STR, BYTES), Waits(NONE)),
    "settle": ((H,), Waits(NONE)),
    "script": ((H, AS_SYSTEM), Waits(NONE)),
    "commit": ((H,), Waits(NONE)),
    "rollback": ((H,), Waits(NONE)),
    "close": ((H,), NONE),
    "close_cursor": ((H,), NONE),
    "in_transaction": ((H,), BOOL),
    "total_changes": ((H,), INT),
    "rowcount": ((H,), INT),
    "lastrowid": ((H,), INT),
    "has_lastrowid": ((H,), BOOL),
    "name_rows": ((H,), NONE),
    "names_rows": ((H,), BOOL),
    "names": ((H,), STR),
    "described": ((H,), BOOL),
}
NATIVES: Natives = native_table({f"sqlite_{name}": given for name, given in SIGNATURES.items()}, (SQLITE,))
HIDDEN = "$sqlite_"
CONNECT = HIDDEN + "connect"
SCOPE = "SqliteScope"
CONNECTION = "SqliteConnection"
CURSOR = "SqliteCursor"
ROW = "SqliteRow"
ROW_CURSOR = "SqliteRowCursor"
IS_ROW = HIDDEN + "is_row"
NAME_ROWS = "$name_rows"
WARNING = "SqliteWarning"
ERRORS = (
    "Error",
    "Warning",
    "InterfaceError",
    "DatabaseError",
    "DataError",
    "OperationalError",
    "IntegrityError",
    "InternalError",
    "ProgrammingError",
    "NotSupportedError",
)
CLASSES = {name: name for name in ERRORS} | {"Warning": WARNING}
NAMES = (*CLASSES.values(), CONNECTION, CURSOR, SCOPE, ROW, ROW_CURSOR)
IMPORTS = "from typing import Self\nfrom typethon import inout, own\n"
LOOSE_IMPORTS = "from collections.abc import Iterator\nfrom typing import Any\n"

ERROR_CLASSES = """
class SqliteWarning(Exception):
    pass


class Error(Exception):
    pass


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
"""

CURSOR_CLASS = """
class SqliteCursor:
    def __init__(self, *, ttw__h: own[ttw__sqlite_handle]) -> None:
        self.ttw__h: ttw__sqlite_handle = ttw__h

    def execute(self, sql: str, parameters: bytes = b"") -> "SqliteCursor":
        ttw__native_sqlite_execute(self.ttw__h, sql, parameters, False)
        return SqliteCursor(ttw__h=ttw__native_sqlite_share(self.ttw__h))

    def executemany(self, sql: str, seq_of_parameters: bytes) -> "SqliteCursor":
        ttw__native_sqlite_execute(self.ttw__h, sql, seq_of_parameters, True)
        return SqliteCursor(ttw__h=ttw__native_sqlite_share(self.ttw__h))

    def executescript(self, sql_script: str) -> "SqliteCursor":
        ttw__native_sqlite_script(self.ttw__h, sql_script)
        return SqliteCursor(ttw__h=ttw__native_sqlite_share(self.ttw__h))

    def close(self) -> None:
        ttw__native_sqlite_close_cursor(self.ttw__h)

    @property
    def rowcount(self) -> int:
        return ttw__native_sqlite_rowcount(self.ttw__h)

    @property
    def lastrowid(self) -> int | None:
        if ttw__native_sqlite_has_lastrowid(self.ttw__h):
            return ttw__native_sqlite_lastrowid(self.ttw__h)
        return None

    @property
    def description(self) -> tuple[$described, ...] | None:
        if not ttw__native_sqlite_described(self.ttw__h):
            return None
        names = ttw__native_sqlite_names(self.ttw__h).split("\\0")
        found: list[$described] = [(name, None, None, None, None, None, None) for name in names]
        return tuple(found)

    def ttw__name_rows(self) -> None:
        ttw__native_sqlite_name_rows(self.ttw__h)
"""

DESCRIBED = f"tuple[str{', str | None' * 6}]"

FETCHED = """
    def fetchone(self) -> bytes:
        return b""

    def fetchall(self) -> bytes:
        return b""

    def fetchmany(self, size: int = 1) -> bytes:
        return b""
"""

LOOPED = """
    def __iter__(self) -> Iterator[$item]:
        while True:
            row: $found = self.fetchone()
            if row is None:
                return
            yield row
"""

ROW_CLASS = """
class SqliteRow:
    def __init__(self, *, ttw__cells: own[Any], ttw__names: own[list[str]], ttw__named: bool) -> None:
        self.ttw__cells: Any = ttw__cells
        self.ttw__names: list[str] = ttw__names
        self.ttw__named: bool = ttw__named

    def __len__(self) -> int:
        return len(self.ttw__cells)

    def __getitem__(self, key: int | str) -> Any:
        if isinstance(key, int):
            return self.ttw__cells[key]
        if not self.ttw__named:
            raise TypeError("tuple indices must be integers or slices, not str")
        return self.ttw__cells[self.ttw__place(key)]

    def ttw__place(self, key: str) -> int:
        lowered = key.lower()
        for at in range(len(self.ttw__names)):
            name = self.ttw__names[at]
            if name == key or (name.isascii() and key.isascii() and name.lower() == lowered):
                return at
        raise IndexError("No item with that key")

    def __iter__(self) -> Iterator[Any]:
        for at in range(len(self.ttw__cells)):
            yield self.ttw__cells[at]

    def keys(self) -> list[str]:
        if not self.ttw__named:
            raise AttributeError("'tuple' object has no attribute 'keys'")
        return list(self.ttw__names)


def ttw__sqlite_is_row(row: SqliteRow) -> bool:
    return row.ttw__named
"""

ROWS_FETCHED = """
    def fetchone(self) -> SqliteRow | None:
        names = ttw__native_sqlite_names(self.ttw__h).split("\\0")
        cells: Any = SqliteCursor(ttw__h=ttw__native_sqlite_share(self.ttw__h)).fetchone()
        if cells is None:
            return None
        return SqliteRow(ttw__cells=cells, ttw__names=names, ttw__named=ttw__native_sqlite_names_rows(self.ttw__h))

    def fetchall(self) -> list[SqliteRow]:
        return self.fetchmany(-1)

    def fetchmany(self, size: int = 1) -> list[SqliteRow]:
        rows: list[SqliteRow] = []
        while True:
            row = self.fetchone()
            if row is None:
                return rows
            rows.append(row)
            if len(rows) == size:
                return rows
"""

CONNECTIONS = """
class SqliteConnection:
    def __init__(self, *, ttw__h: own[ttw__sqlite_handle]) -> None:
        self.ttw__h: ttw__sqlite_handle = ttw__h

    def cursor(self) -> SqliteCursor:
        return SqliteCursor(ttw__h=ttw__native_sqlite_cursor(self.ttw__h))

    def execute(self, sql: str, parameters: bytes = b"") -> SqliteCursor:
        h = ttw__native_sqlite_cursor(self.ttw__h)
        ttw__native_sqlite_execute(h, sql, parameters, False)
        return SqliteCursor(ttw__h=h)

    def ttw__later(self, sql: str, parameters: bytes = b"") -> SqliteCursor:
        h = ttw__native_sqlite_cursor(self.ttw__h)
        ttw__native_sqlite_later(h, sql, parameters)
        return SqliteCursor(ttw__h=h)

    def ttw__settle(self) -> None:
        ttw__native_sqlite_settle(self.ttw__h)

    def executemany(self, sql: str, seq_of_parameters: bytes) -> SqliteCursor:
        h = ttw__native_sqlite_cursor(self.ttw__h)
        ttw__native_sqlite_execute(h, sql, seq_of_parameters, True)
        return SqliteCursor(ttw__h=h)

    def executescript(self, sql_script: str) -> SqliteCursor:
        h = ttw__native_sqlite_cursor(self.ttw__h)
        ttw__native_sqlite_script(h, sql_script)
        return SqliteCursor(ttw__h=h)

    def commit(self) -> None:
        ttw__native_sqlite_commit(self.ttw__h)

    def rollback(self) -> None:
        ttw__native_sqlite_rollback(self.ttw__h)

    def close(self: inout[Self]) -> None:
        ttw__native_sqlite_close(self.ttw__h)

    @property
    def in_transaction(self) -> bool:
        return ttw__native_sqlite_in_transaction(self.ttw__h)

    @property
    def total_changes(self) -> int:
        return ttw__native_sqlite_total_changes(self.ttw__h)

    def ttw__name_rows(self) -> None:
        ttw__native_sqlite_name_rows(self.ttw__h)


class SqliteScope:
    def __init__(self, conn: SqliteConnection) -> None:
        self.h: ttw__sqlite_handle = ttw__native_sqlite_share(conn.ttw__h)

    def __enter__(self) -> None:
        pass

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        if exc_type is None:
            try:
                ttw__native_sqlite_commit(self.h)
            except Exception:
                ttw__native_sqlite_rollback(self.h)
                raise
        else:
            ttw__native_sqlite_rollback(self.h)


def ttw__sqlite_connect(
    database: str,
    timeout: float = 5.0,
    detect_types: int = 0,
    isolation_level: str | None = "",
    check_same_thread: bool = True,
    uri: bool = False,
) -> SqliteConnection:
    level = ""
    if isolation_level is not None:
        level = isolation_level.upper()
    if level != "" and level != "DEFERRED" and level != "IMMEDIATE" and level != "EXCLUSIVE":
        raise ValueError("isolation_level string must be '', 'DEFERRED', 'IMMEDIATE', or 'EXCLUSIVE'")
    if detect_types != 0:
        raise NotSupportedError("detect_types is not supported")
    return SqliteConnection(ttw__h=ttw__native_sqlite_open(database, timeout, level, isolation_level is not None, uri))
"""


def looped(item: str, found: str) -> str:
    return LOOPED.replace("$item", item).replace("$found", found)


def prelude(named: bool, loops: bool) -> str:
    cursor = CURSOR_CLASS.replace("$described", DESCRIBED)
    plain = cursor + FETCHED
    if not named:
        found = looped("Any", "Any") if loops else ""
        return (LOOSE_IMPORTS if loops else "") + IMPORTS + ERROR_CLASSES + plain + found + CONNECTIONS
    rows = cursor.replace(CURSOR, ROW_CURSOR) + ROWS_FETCHED + looped(ROW, f"{ROW} | None")
    connections = CONNECTIONS.replace(CURSOR, ROW_CURSOR)
    return LOOSE_IMPORTS + IMPORTS + ERROR_CLASSES + plain + ROW_CLASS + rows + connections
