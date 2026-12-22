import sqlite3


def store(conn: sqlite3.Connection, key: str, blob: bytes, tags: list[str]) -> None:
    conn.execute("INSERT INTO docs (key, body, tags) VALUES (?, ?, ?)", (key, blob, ",".join(tags)))


def fetch(conn: sqlite3.Connection, key: str) -> tuple[bytes, list[str]] | None:
    row: tuple[bytes, str] | None = conn.execute("SELECT body, tags FROM docs WHERE key = ?", (key,)).fetchone()
    if row is None:
        return None
    body, tags = row
    return body, tags.split(",")


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE docs (key TEXT PRIMARY KEY, body BLOB, tags TEXT)")
    store(conn, "a", b"\x00\x01\xff", ["x", "y"])
    store(conn, "e", b"", [])
    store(conn, "u", "héllo 世界".encode(), ["ü"])
    for key in ["a", "e", "u", "zz"]:
        print(key, fetch(conn, key))
    named = {"key": "d", "body": "text body", "tags": "t"}
    conn.execute("INSERT INTO docs (key, body, tags) VALUES (:key, :body, :tags)", named)
    kinds: list[tuple[str, str, str]] = conn.execute("SELECT key, typeof(body), tags FROM docs ORDER BY key").fetchall()
    print(kinds)
    texts: list[tuple[str]] = conn.execute("SELECT tags || '!' FROM docs ORDER BY key").fetchall()
    print([t[0] for t in texts])
    blobs: list[tuple[bytes | None]] = conn.execute("SELECT NULL UNION ALL SELECT x'ff00'").fetchall()
    print(blobs)
    conn.commit()
    conn.close()


if __name__ == "__main__":
    main()
