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
}
NATIVES: Natives = native_table({f"sqlite_{name}": given for name, given in SIGNATURES.items()}, (SQLITE,))
HIDDEN = "$sqlite_"
CONNECT = HIDDEN + "connect"
SCOPE = "SqliteScope"
CONNECTION = "SqliteConnection"
CURSOR = "SqliteCursor"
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
NAMES = (*CLASSES.values(), CONNECTION, CURSOR, SCOPE)
IMPORTS = "from typing import Self\nfrom typethon import inout, own\n"

PRELUDE = """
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

    def fetchone(self) -> bytes:
        return b""

    def fetchall(self) -> bytes:
        return b""

    def fetchmany(self, size: int = 1) -> bytes:
        return b""


class SqliteConnection:
    def __init__(self, *, ttw__h: own[ttw__sqlite_handle]) -> None:
        self.ttw__h: ttw__sqlite_handle = ttw__h

    def cursor(self) -> SqliteCursor:
        return SqliteCursor(ttw__h=ttw__native_sqlite_cursor(self.ttw__h))

    def execute(self, sql: str, parameters: bytes = b"") -> SqliteCursor:
        h = ttw__native_sqlite_cursor(self.ttw__h)
        ttw__native_sqlite_execute(h, sql, parameters, False)
        return SqliteCursor(ttw__h=h)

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
