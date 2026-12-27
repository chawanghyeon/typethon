import json
from typing import Any, Self

from typethon import inout


class Connection:
    def __init__(self) -> None:
        self.banner: str | None = None
        self.limit: int | None = None

    def start(self: inout[Self]) -> str:
        self.banner = "ready"
        self.limit = 3
        return "started "


def greet(conn: inout[Connection]) -> str:
    return conn.start() + conn.banner


def fits(conn: Connection, n: int) -> bool:
    return 0 < n < conn.limit


def shown(conn: Connection, n: int) -> str:
    return str(n) + conn.banner


def advance(state: inout[Any]) -> int:
    state["pos"] = 11
    return 1


def main() -> None:
    conn = Connection()
    print(fits(conn, -1))
    print(greet(conn), shown(conn, 2), fits(conn, 2))
    state = json.loads('{"pos": 1}')
    print(advance(state) + state["pos"])


if __name__ == "__main__":
    main()
