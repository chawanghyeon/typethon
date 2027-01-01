from dataclasses import dataclass


@dataclass
class Row:
    name: str
    n: int


def joined(a: str, b: str, n: int) -> str:
    return f"{a}-{n}:{b}{n}{a}"


def main() -> None:
    a = "é" * 3
    b = "x" * 100
    print(a + b + a + "!", len(a + b + b + a))
    print(b"ab" + b"" + b"cd" + b"e", a + "" + a)
    for n in [0, -1, 9, 10, 99, 100, 9223372036854775807, -9223372036854775808]:
        print(joined(a, "b", n), len(f"{n}{b}{n}"))
    words = ["commonprefix" + str(n % 7) + "tail" * (n % 3) + str(n % 11) for n in range(200)]
    rows = [Row(word, at % 5) for at, word in enumerate(words)]
    print([row.name for row in sorted(rows, key=lambda row: (row.n, row.name))][::17])
    print([row.name for row in sorted(rows, key=lambda row: (row.n, row.name), reverse=True)][::17])
    print(sorted(words)[::23], sorted(["", "\0", "a\0", "a", "a\0b", "é", "z" * 9, "z" * 8])[:8])
    print(sorted([(3, "b"), (3, "a"), (-9223372036854775808, "z"), (9223372036854775807, ""), (3, "a")]))
    numbers = [(n * 7919) % 100003 - 50000 for n in range(40000)]
    print(sum(at * n for at, n in enumerate(sorted(numbers))), sorted(numbers, reverse=True)[:3])
    table = {n: n * 2 for n in range(1000)}
    for n in range(0, 1000, 3):
        del table[n]
    print(len(table), sum(table), {3, 1, 2} | {5}, len(set(numbers)))


if __name__ == "__main__":
    main()
