def numbers(count: int, seed: int) -> list[int]:
    made: list[int] = []
    for _ in range(count):
        seed = (seed * 1103515245 + 12345) % 2147483648
        made.append(seed // 65536)
    return made


def digest(order: list[int]) -> int:
    total = 0
    for at in order:
        total = (total * 1000003 + at) % 2147483647
    return total


def main() -> None:
    words = ["", "a", "ab", "abcdefgh", "abcdefghi", "abcdefgh\0", "é", "eé", "z" * 40, "z" * 39 + "y"]
    for count in [0, 1, 2, 15, 16, 17, 33, 1000]:
        drawn = numbers(count, count + 1)
        rows = [(n % 7, words[n % len(words)], n % 5 - 2.5, i) for i, n in enumerate(drawn)]
        for backwards in [False, True]:
            by_text = sorted(rows, key=lambda r: r[1], reverse=backwards)
            by_pair = sorted(rows, key=lambda r: (r[0], r[1]), reverse=backwards)
            by_float = sorted(rows, key=lambda r: (r[2], -r[0]), reverse=backwards)
            whole = sorted(rows, reverse=backwards)
            print(count, backwards, *[digest([r[3] for r in o]) for o in [by_text, by_pair, by_float, whole]])
        rows.sort(key=lambda r: r[1])
        print(rows[:3], sorted(r[1] for r in rows)[-2:], sorted({r[0] for r in rows}, reverse=True))
    print(sorted([True, False, True]), sorted([-0.0, 0.0, -1.5]), sorted([2**62, -(2**62), 0]))
    lists = [["b"], ["a", "z"], ["a"], []]
    lists.sort()
    print(lists, sorted([b"b", b"\xff", b"a"], reverse=True))


if __name__ == "__main__":
    main()
