class Span:
    def __init__(self, start, end):
        self.start: int = start
        self.end: int = end

    def __eq__(self, other):
        if not isinstance(other, Span):
            return NotImplemented
        return self.start == other.start

    def __lt__(self, other):
        return self.start < other.start

    def __contains__(self, at):
        return self.start <= at < self.end

    def __getitem__(self, i):
        return self.start + i

    def __add__(self, other):
        return Span(self.start, other.end)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        print("left")


class ParseError(ValueError):
    def __init__(self, message, line):
        super().__init__(message)
        self.line: int = line


def total(*parts, **named):
    n = 0
    for p in parts:
        n += p
    for v in named.values():
        n += v
    return n


def parse(text):
    if not text:
        raise ParseError("empty", 3)
    return len(text)


def show(f, xs):
    for x in xs:
        print(f(x))


def scale(xs, by=2):
    return [x * by for x in xs]


def main():
    a, b = Span(1, 4), Span(2, 9)
    print(a < b, a == b, 3 in a, a[2], (a + b).end)
    print(total(1, 2), total(3, x=4), total(*[5, 6]))
    with Span(1, 4) as s:
        print(s.end)
    try:
        parse("")
    except ParseError as e:
        print(e, e.line)
    print(parse("abc"))
    show(parse, ["a", "bc"])
    print(scale([1, 2]))


if __name__ == "__main__":
    main()
