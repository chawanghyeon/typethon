import asyncio


class Meter:
    def __init__(self) -> None:
        self.seen = 0


async def read(meter: Meter, amount: int) -> None:
    await asyncio.sleep(0)
    meter.seen += amount


async def main() -> None:
    meter = Meter()
    await asyncio.gather(read(meter, 1), read(meter, 2))
    print(meter.seen)


if __name__ == "__main__":
    asyncio.run(main())
