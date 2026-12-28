import asyncio


class Named(asyncio.BoundedSemaphore):
    def __init__(self, name: str, value: int) -> None:
        super().__init__(value)
        self.name: str = name


async def main() -> None:
    named = Named("n", 1)
    async with named:
        print(named.name, named.locked())
    try:
        named.release()
        print("released")
    except ValueError as error:
        print(error)


if __name__ == "__main__":
    asyncio.run(main())
