import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException

app = FastAPI()


def get_db() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    try:
        conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, price REAL)")
        stock: list[tuple[str, float]] = [("pen", 1.5), ("ink", 4.0), ("pad", 2.25)]
        conn.executemany("INSERT INTO items (name, price) VALUES (?, ?)", stock)
        conn.commit()
        yield conn
    finally:
        conn.close()


Db = Annotated[sqlite3.Connection, Depends(get_db)]


@app.get("/names")
def names(db: Db) -> list[str]:
    rows: list[tuple[str]] = db.execute("SELECT name FROM items ORDER BY id").fetchall()
    return [row[0] for row in rows]


@app.get("/price/{name}")
def price_of(name: str, db: Db) -> dict[str, float]:
    row: tuple[float] | None = db.execute("SELECT price FROM items WHERE name = ?", (name,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="no such item")
    return {"price": row[0]}


@app.post("/items")
def add(name: str, cost: float, db: Db) -> dict[str, int]:
    try:
        with db:
            db.execute("INSERT INTO items (name, price) VALUES (?, ?)", (name, cost))
    except sqlite3.IntegrityError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    count: list[tuple[int]] = db.execute("SELECT COUNT(*) FROM items").fetchall()
    return {"count": count[0][0]}


def scratch() -> Iterator[sqlite3.Connection]:
    yield sqlite3.connect(":memory:")


@app.get("/scratch")
def read_scratch(db: Annotated[sqlite3.Connection, Depends(scratch)]) -> int:
    row: tuple[int] | None = db.execute("SELECT 41 + 1").fetchone()
    return 0 if row is None else row[0]
