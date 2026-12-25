import asyncio


class Session:
    async def __aenter__(self) -> int:
        return 3

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        print("out")


class Holder:
    def __init__(self) -> None:
        self.session: Session = Session()

    async def run(self) -> None:
        async with self.session as number:
            print(number)


async def main() -> None:
    await Holder().run()


if __name__ == "__main__":
    asyncio.run(main())
