import asyncio


class Box:
    def __init__(self, text: str) -> None:
        self.text: str = text


class Shelf:
    def __init__(self) -> None:
        self.box: Box | None = Box("first")


SHELF: Shelf = Shelf()
NAMES: list[str] = ["a"]
ROWS: list[list[str]] = [["x"]]


async def show(box: Box) -> None:
    await asyncio.sleep(0)
    print(box.text)


async def words(names: list[str]) -> None:
    await asyncio.sleep(0)
    print(len(names))


async def empty() -> None:
    global ROWS
    ROWS.clear()


async def named(shelf: Shelf) -> None:
    if shelf.box is not None:
        await asyncio.sleep(0)
        print(shelf.box.text)


async def main() -> None:
    global SHELF, NAMES
    if SHELF.box is None:
        return
    one = asyncio.create_task(show(SHELF.box))
    two = asyncio.create_task(words(NAMES))
    three = asyncio.create_task(empty())
    await words(ROWS[0])
    SHELF.box = Box("second")
    NAMES = ["b", "c"]
    await one
    await two
    await three
    await named(SHELF)


if __name__ == "__main__":
    asyncio.run(main())
