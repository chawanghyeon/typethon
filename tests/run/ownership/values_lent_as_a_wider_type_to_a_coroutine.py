import asyncio
from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class A:
    n: list[int]


@dataclass
class B:
    s: list[str]


async def one(x: A | B) -> int:
    await asyncio.sleep(0.001)
    return len(x.n) if isinstance(x, A) else 10 * len(x.s)


async def maybe(x: list[int] | None) -> int:
    await asyncio.sleep(0.001)
    return 0 if x is None else sum(x)


async def deep(x: A | B, k: int) -> int:
    if k == 0:
        return await one(x)
    return 1 + await deep(x, k - 1)


async def outer(k: int) -> None:
    a = A([1, 2, 3])
    b = B(["x"])
    print(await one(a), await one(b), await maybe(a.n), await maybe(None))
    print(await deep(a, k), await deep(b, k))


def items(x: A | B, m: list[int] | None) -> int:
    total = 0
    for v in stepped(x, m):
        total += v
    return total


def stepped(x: A | B, m: list[int] | None) -> Iterator[int]:
    yield 1
    if isinstance(x, A):
        yield from x.n
    yield 0 if m is None else len(m)


def main() -> None:
    asyncio.run(outer(3))
    a = A([5])
    it = stepped(a, a.n)
    print(next(it), next(it), next(it))
    print(items(A([4, 5]), [1]), items(B([]), None))


if __name__ == "__main__":
    main()
