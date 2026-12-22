from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class P:
    n: int


def gen() -> Iterator[list[int]]:
    yield [1]
    yield []
    yield [2, 3]


def main() -> None:
    xs = [1, 2, 3, 4]
    for x in filter(lambda n: n % 2 == 0, xs):
        print(x)
    print("last", len(xs))
    for a, b in map(lambda n: (n, n * n), xs):
        if a == 2:
            continue
        print(a, b)
    print("end")
    for i, j in filter(lambda p: p[0] < p[1], [(1, 2), (3, 1), (0, 5)]):
        print(i, j)
    ps = [P(1), P(2)]
    for p in filter(lambda q: q.n > 1, ps):
        p.n += 10
    print(ps, [q.n for q in filter(lambda r: r.n > 1, ps)])
    print(list(filter(lambda r: len(r) > 0, gen())), sum(map(len, gen())))
    words = ["b", "a"]
    print(",".join(map(str, words)))
    for k, u in enumerate([(1, 2)]):
        print(k, u)
    for n, w in zip(range(10), words, strict=False):
        print(n, w)
    for n, row in enumerate(gen(), 1):
        row.append(n)
        print(row)
        if n == 2:
            break


if __name__ == "__main__":
    main()
