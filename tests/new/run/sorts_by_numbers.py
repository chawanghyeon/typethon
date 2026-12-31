from dataclasses import dataclass
from functools import total_ordering


@dataclass(order=True)
class Ver:
    major: int
    name: str


def main() -> None:
    seed = 5
    ints: list[int] = []
    floats: list[float] = []
    texts: list[str] = []
    pairs: list[tuple[str, int]] = []
    vers: list[Ver] = []
    rows: list[list[int]] = []
    for i in range(120):
        seed = (seed * 1103515245 + 12345) % 2147483648
        v = seed // 65536
        ints.append(v % 200 - 100)
        floats.append((v % 77 - 30) / 4 * (0.0 if v % 5 == 0 else 1.0))
        texts.append(["", "a", "prefix_long", "é한", "b\0", "b"][v % 6] + ("x" * (v % 13)) + str(v % 9))
        pairs.append((texts[-1], v % 3))
        vers.append(Ver(v % 5, texts[-1]))
        rows.append([v % 3, v % 4, v % 5][: v % 4])
    for reverse in [False, True]:
        print(sorted(ints, reverse=reverse))
        print(sorted(floats, reverse=reverse))
        print(sorted(texts, reverse=reverse))
        print(sorted(pairs, reverse=reverse))
        print(sorted(vers, reverse=reverse))
        print(sorted(rows, reverse=reverse))
        print(sorted(range(120), key=lambda i: texts[i], reverse=reverse))
        print(sorted(range(120), key=lambda i: floats[i], reverse=reverse))
        print(sorted(range(120), key=lambda i: (ints[i] > 0, texts[i]), reverse=reverse))
        print(sorted(range(120), key=lambda i: (ints[i] % 7, floats[i]), reverse=reverse))
        print(sorted(range(120), key=lambda i: (ints[i] % 7, texts[i], -i), reverse=reverse))
        print(sorted(range(120), key=lambda i: (texts[i], rows[i][:]), reverse=reverse))
        print(sorted(range(120), key=lambda i: (rows[i][:], i), reverse=reverse))
        print(sorted(range(120), key=lambda i: (ints[i] % 3, (floats[i], texts[i])), reverse=reverse))
        print(sorted(range(120), key=lambda i: -ints[i], reverse=reverse))
    none: list[int] = []
    none.sort()
    print(none, sorted([3]), sorted([2, 1]))


if __name__ == "__main__":
    main()
