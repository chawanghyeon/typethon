import asyncio


async def get(url: str, headers: dict[str, str] | None = None, tags: list[str] | None = None) -> str:
    await asyncio.sleep(0)
    shown = "none" if headers is None else str(len(headers))
    await asyncio.sleep(0)
    return f"{url} {shown} {tags is None}"


async def main() -> None:
    urls = ["a", "b", "c"]
    print(await asyncio.gather(get("x"), get("y", None)))
    print(await asyncio.gather(*[get(u) for u in urls]))
    tasks = [asyncio.create_task(get(u, tags=None)) for u in urls]
    for t in tasks:
        print(await t)
    print(await get("z", {"a": "b"}), await get("w"))


if __name__ == "__main__":
    asyncio.run(main())
