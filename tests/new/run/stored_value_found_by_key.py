import asyncio
from collections.abc import Iterator


def many(d: dict[str, list[str]]) -> Iterator[str]:
    x = d.get("a")
    yield "s"
    if x is not None:
        for t in x:
            yield t
    y = d.get("q", ["dflt"])
    yield y[0]


async def waits(d: dict[str, list[str]]) -> int:
    x = d.get("a")
    y = d.get("zz", ["p" * 30])
    await asyncio.sleep(0)
    return len(x or []) + len(y[0])


def temp() -> None:
    x = {"a": ["1" * 40]}.get("a")
    print(x)
    y = {"a": ["1"]}.get("b", ["3" * 30])
    y.append("4")
    print(y)
    for i in range(3):
        z = {"a": [str(i) * 20]}.get("a")
        print(z)
    print(list(many({"a": ["x", "y" * 30]})))
    print(asyncio.run(waits({"a": ["x", "y" * 30]})))
    n: dict[str, dict[str, list[int]]] = {"a": {"b": [1]}}
    inner = n.get("a", {}).get("b", [])
    inner.append(5)
    print(n, inner)
    got = n.get("a")
    if got is not None and (deep := got.get("b")) is not None:
        deep.append(7)
    print(n)


if __name__ == "__main__":
    temp()
