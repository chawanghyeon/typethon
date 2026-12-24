import asyncio


async def main() -> None:
    locks = [asyncio.Lock(), asyncio.Lock()]
    same = locks.copy()
    same.append(asyncio.Lock())
    await locks[0].acquire()
    print(len(locks), len(same), same[0].locked(), same[1].locked())
    locks[0].release()
    print(same[0].locked())


if __name__ == "__main__":
    asyncio.run(main())
