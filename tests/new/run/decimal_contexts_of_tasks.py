import asyncio
from decimal import Decimal, getcontext, localcontext


async def divide(digits: int) -> Decimal:
    getcontext().prec = 28
    with localcontext() as context:
        context.prec = digits
        await asyncio.sleep(0)
        first = Decimal(1) / 3
        await asyncio.sleep(0)
    return first + Decimal(1) / 3


async def main() -> None:
    for total in await asyncio.gather(divide(3), divide(5), divide(9)):
        print(total)
    print(getcontext().prec)


if __name__ == "__main__":
    asyncio.run(main())
