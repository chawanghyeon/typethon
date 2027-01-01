import asyncio


class Checker:
    def __init__(self, limit: int) -> None:
        self.limit: int = limit

    async def __call__(self, asked: int, name: str = "row") -> str:
        await asyncio.sleep(0)
        if asked > self.limit:
            raise ValueError(f"{name} {asked} is over {self.limit}")
        return f"{name} {asked}"


class Gate:
    def __init__(self) -> None:
        self.seen: list[str] = []

    async def __aenter__(self) -> list[str]:
        await asyncio.sleep(0)
        return ["in"]

    async def __aexit__(self, kind: object, error: object, trace: object) -> bool:
        await asyncio.sleep(0)
        return error is not None
