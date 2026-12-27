import asyncio
from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class Person:
    name: str


def by_field(first: Person, second: Person) -> None:
    name = first.name

    def letters() -> Iterator[str]:
        for i in range(3):
            yield name[i]

    it = letters()
    name = second.name
    print(list(it), name)


async def by_item(names: list[str]) -> None:
    name = names[0]

    async def show() -> None:
        await asyncio.sleep(0)
        print(name)

    task = asyncio.create_task(show())
    name = names[1]
    await task
    print(name)


async def main() -> None:
    by_field(Person("ann"), Person("bob"))
    await by_item(["ann", "bob"])


if __name__ == "__main__":
    asyncio.run(main())
