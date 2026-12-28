import asyncio
from collections import defaultdict


def make() -> asyncio.Lock:
    return asyncio.Lock()


def main() -> None:
    named = defaultdict(asyncio.Lock)
    made = defaultdict(lambda: asyncio.Lock())
    built = defaultdict(make)
    print(len(named), len(made), len(built))


if __name__ == "__main__":
    main()
