import asyncio
from typing import Any


class Shape:
    LIMIT = 9

    def __init__(self, n, label="square"):
        self.n = n
        self.label, self.seen = label, 0
        self.sides = []
        self.sides.append(n)

    def area(self):
        return self.n * self.n

    def named(self, prefix, note=None):
        if note is None:
            return None
        return prefix + self.label + note


class Failed(Exception):
    def __init__(self, code):
        super().__init__(f"failed with {code}")
        self.code = code


stock = {}


def put(name, count):
    stock[name] = count


def countdown(n):
    while n > 0:
        yield n
        n -= 1


def fail(code):
    raise Failed(code)


def loaded(value: Any):
    return value


async def later(
    n,
):
    await asyncio.sleep(0)
    return [n]


async def main():
    shape = Shape(3)
    print(shape.area(), shape.named("a "), shape.named("a ", "!"), shape.sides, shape.seen)
    put("pear", 2)
    print(stock, list(countdown(3)), loaded(1), await later(4))

    def twice(k):
        return k * 2

    print(twice(5))
    try:
        fail(7)
    except Failed as err:
        print(err.code, err)


if __name__ == "__main__":
    asyncio.run(main())
