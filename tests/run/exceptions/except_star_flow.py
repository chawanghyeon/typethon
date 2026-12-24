import asyncio


class Status(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"status {code}")
        self.code: int = code


def names(errors: tuple[Exception, ...]) -> list[str]:
    return [f"{type(e).__name__}: {e}" for e in errors]


def loops(n: int) -> int:
    total = 0
    for i in range(n):
        try:
            if i % 2:
                raise ExceptionGroup("odd", [ValueError(f"i {i}"), Status(400 + i)])
            total += 1
        except* ValueError as eg:
            for e in eg.exceptions:
                if str(e) == "i 1":
                    continue
                total += 10
                break
        except* Status as eg:
            print(names(eg.exceptions))
            total += 100
    return total


def nested() -> None:
    try:
        try:
            raise ExceptionGroup("in", [ValueError("v"), TypeError("t"), Status(500)])
        except* ValueError as eg:
            print("inner", names(eg.exceptions))
            try:
                raise KeyError("inside")
            except* KeyError as other:
                print("deeper", names(other.exceptions))
    except* TypeError as eg:
        print("outer", names(eg.exceptions))


async def work(n: int) -> int:
    await asyncio.sleep(0)
    if n == 2:
        raise ExceptionGroup("work", [ValueError(f"n {n}")])
    return n


async def run() -> None:
    for n in range(1, 4):
        try:
            print(await work(n))
        except* ValueError as eg:
            print("failed", await work(n + 5), names(eg.exceptions))


async def main() -> None:
    print(loops(4))
    try:
        nested()
    except ExceptionGroup as eg:
        print("left", eg, names(eg.exceptions))
    await run()


if __name__ == "__main__":
    asyncio.run(main())
