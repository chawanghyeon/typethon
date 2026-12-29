import json
import sqlite3
from typing import Any


def marked(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [{**row, "seen": True} for row in conn.execute("SELECT * FROM a").fetchall()]


def merged(text: str, more: list[Any]) -> list[Any]:
    found = json.loads(text) + more
    return found


if __name__ == "__main__":
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE a (id INTEGER)")
    db.execute("INSERT INTO a VALUES (1)")
    print(marked(db), merged("[1]", [2]))
