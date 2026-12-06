def main() -> None:
    words = ["pear", "fig", "pear", "kiwi", "fig", "apple"]
    lengths = {len(w) for w in words}
    print(lengths, {n * n for n in range(-6, 7)}, {n % 7 for n in range(100) if n % 3 == 0})
    print(set([5, 3, 9, 3, 100, -1, -2]), set(lengths), set([n * 41 for n in range(30)]))
    unique = set(words)
    letters = set("mississippi")
    print(len(unique), "fig" in unique, len(letters), "s" in letters, "z" in letters)
    grid = [[1, 2], [2, 3], [3, 4]]
    print({x for row in grid for x in row}, {x + y for row in grid for x in row for y in row if x != y})
    seen = {w[0] for w in words}
    print(len(seen), "p" in seen, set([True, False, True]), set(range_like(12)))
    print({x for x in [1, 2, 3] if x > 5})


def range_like(n: int) -> list[int]:
    return [i * 1000003 % 97 for i in range(n)]


if __name__ == "__main__":
    main()
