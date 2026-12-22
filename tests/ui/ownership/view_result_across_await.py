from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


import asyncio


def active(users: list[User]) -> list[User]:
    return [u for u in users if u.active]


async def main() -> None:
    users = [User("a", True), User("b", False)]
    matching = active(users)
    await asyncio.sleep(0)
    print(len(matching))


if __name__ == "__main__":
    asyncio.run(main())
