import asyncio


async def square(x: int) -> int:
    await asyncio.sleep(float(4 - x) * 0.01)
    print("square", x)
    return x * x


async def label(n: int) -> str:
    await asyncio.sleep(0)
    return f"label-{n}"


async def main() -> None:
    xs = [1, 2, 3]
    print(await asyncio.gather(*[square(x) for x in xs]))
    tasks = [asyncio.create_task(label(n)) for n in xs]
    print(await asyncio.gather(*tasks))
    print(tasks[0].done(), tasks[0].cancelled())
    nothing: list[int] = []
    print(await asyncio.gather(*[square(x) for x in nothing]))


if __name__ == "__main__":
    asyncio.run(main())
