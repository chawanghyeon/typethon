from dataclasses import dataclass


def f(rows: list[tuple[str, int, float]]) -> None:
    for _, _, x in rows:
        print(x)
    for _, _, x in sorted(rows, key=lambda row: row[1]):
        print(x)
    _, _, y = rows[0]
    print(y)
    for _ in range(2):
        print("again")
    for _, z in [([1], "a"), ([2], "b")]:
        print(z)
    print([n for _, n, _ in rows], {k: 1 for k, _, _ in rows})


def g(rows: list[tuple[str, int]]) -> int:
    def last() -> str:
        return kept

    kept = "none"
    for kept, _ in rows:
        pass
    return len(last())


rows = [("a", 1, 2.5), ("b", 2, 3.5)]
for _, _, x in rows:
    print(x)
_, _, w = rows[0]
print(w)


@dataclass
class P:
    name: str
    size: int = 0


def next_of(size: int) -> int:
    name = size + 1
    return name


for name in ["a", "b"]:
    print(name, next_of(1))
for size in range(2):
    print(size, [name for name in [2.5]], sorted([3, 1], key=lambda name: -name))
if next_of(1) == 2:
    for name in [1]:
        print(name + 1)


def main() -> None:
    f([("a", 1, 2.5), ("b", 2, 3.5)])
    print(g([("abc", 1)]))


if __name__ == "__main__":
    main()
