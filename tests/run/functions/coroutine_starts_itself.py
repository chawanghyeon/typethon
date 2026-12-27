import asyncio


class Loud:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        if not self.name.startswith("f"):
            print("gone", self.name)


async def tree(name: str, depth: int, fails: bool) -> list[str]:
    held = Loud(name)
    if depth == 0:
        await asyncio.sleep(0)
        if fails:
            raise ValueError(name)
        return [held.name]
    left = asyncio.create_task(tree(name + "l", depth - 1, fails))
    parts = await asyncio.gather(tree(name + "a", depth - 1, False), tree(name + "b", depth - 1, False))
    try:
        found = await left
    except ValueError as e:
        found = ["lost " + str(e)]
    async with asyncio.TaskGroup() as g:
        last = g.create_task(tree(name + "g", depth - 1, False))
    return found + parts[0] + parts[1] + last.result()


async def even(n: int) -> bool:
    if n == 0:
        return True
    return await asyncio.create_task(odd(n - 1))


async def odd(n: int) -> bool:
    if n == 0:
        return False
    return await asyncio.wait_for(even(n - 1), 5)


def main() -> None:
    print(asyncio.run(tree("t", 2, False)))
    print(asyncio.run(tree("f", 1, True)))
    print(asyncio.run(even(4)))


if __name__ == "__main__":
    main()
