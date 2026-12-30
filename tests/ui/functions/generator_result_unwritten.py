def picked(xs, limit):
    for x in xs:
        if x > limit:
            return x
        yield x


def pages(names):
    seen = []
    for name in names:
        seen.append(name)
        yield len(name)
    return seen


def nothing(n):
    yield n
    return None


class Walk:
    def __init__(self, items):
        self.items = items

    def steps(self):
        total = 0
        for item in self.items:
            yield item * 2
            total += item
        return total, len(self.items)


def main():
    def inner(n):
        yield n
        return "end"

    def told(n):
        word = yield from inner(n)
        yield len(word)

    for word in told(4):
        print(word)
    for line in shown():
        print(line)
    print(list(nothing(2)))


def shown():
    over = yield from picked([1, 2, 30], 9)
    yield over or 0
    none = yield from picked([1], 9)
    yield 0 if none is None else none
    names = yield from pages(["ab", "c"])
    yield len(names)
    total, count = yield from Walk([1, 2, 3]).steps()
    yield total + count


if __name__ == "__main__":
    main()
