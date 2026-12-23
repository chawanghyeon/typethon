import asyncio


class Chat:
    def __init__(self) -> None:
        self.names: list[str] = []

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        print(writer.get_extra_info("ssl_object"))
        writer.close()


async def main() -> None:
    chats = [Chat()]
    server = await asyncio.start_server(chats[0].serve, "127.0.0.1", 0)
    server.close()
    reader, writer = await asyncio.open_connection("127.0.0.1", 80, ssl=True)
    writer.close()
    by_hand = asyncio.StreamReader()


if __name__ == "__main__":
    asyncio.run(main())
