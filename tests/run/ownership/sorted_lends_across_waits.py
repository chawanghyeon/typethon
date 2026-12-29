import asyncio
from collections.abc import AsyncIterator, Iterator

TABLE: dict[str, list[int]] = {"b" * 40: [1, 2], "a" * 40: [3]}


def names(d: dict[str, list[int]]) -> Iterator[str]:
    for k, v in sorted(d.items()):
        yield f"{k}{len(v)}"


async def later() -> AsyncIterator[int]:
    for _, v in sorted(TABLE.items(), key=lambda p: p[1][0], reverse=True):
        await asyncio.sleep(0)
        yield v[0]


async def shown(d: dict[str, list[int]]) -> int:
    out = 0
    for k, v in sorted(d.items()):
        await asyncio.sleep(0)
        out += len(k) * v[-1]
    return out


async def run() -> None:
    async for n in later():
        print(n)
    print(await shown(TABLE))


def main() -> None:
    d = {"q" * 30: [5], "c" * 30: [6, 7]}
    for name in names(d):
        print(name)
        break
    print(list(names(d)))
    asyncio.run(run())
    best = [k for k, v in sorted(d.items(), key=lambda p: -sum(p[1]))]
    print(best, {k: v[0] for k, v in sorted(TABLE.items())})
    kept = sorted(d.items())
    print(kept[0], len(kept), kept)


if __name__ == "__main__":
    main()
