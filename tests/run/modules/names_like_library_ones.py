import asyncio
import sqlite3

import jwt


class DecodeError(Exception):
    pass


class Connection:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Event:
    def __init__(self, number: int) -> None:
        self.number: int = number


def decoded(token: str) -> str:
    try:
        return str(jwt.decode(token, "a key of thirty-two bytes, or more", algorithms=["HS256"])["sub"])
    except jwt.DecodeError as e:
        raise DecodeError(f"mine: {e}") from None


async def waited(number: int) -> int:
    lock = asyncio.Lock()
    async with lock:
        return Event(number).number


def main() -> None:
    print(decoded(jwt.encode({"sub": "ann"}, "a key of thirty-two bytes, or more", algorithm="HS256")))
    try:
        decoded("nothing")
    except DecodeError as e:
        print(type(e).__name__, e)
    db = sqlite3.connect(":memory:")
    row: tuple[int] | None = db.execute("SELECT 1 + 1").fetchone()
    print(Connection("own").name, row)
    db.close()
    print(asyncio.run(waited(3)))


if __name__ == "__main__":
    main()
