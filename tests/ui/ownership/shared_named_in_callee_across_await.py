import asyncio


class Room:
    def __init__(self) -> None:
        self.names: list[str] = []


room = Room()


async def fill(into: Room, name: str) -> int:
    global room
    await asyncio.sleep(0)
    room.names.append(name)
    return len(into.names)


async def main() -> None:
    print(await fill(room, "a"))


if __name__ == "__main__":
    asyncio.run(main())
