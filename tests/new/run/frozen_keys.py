from dataclasses import dataclass, field


@dataclass(frozen=True)
class Key:
    a: int
    b: str
    note: str = field(default="", compare=False)


@dataclass(frozen=True)
class Pair:
    left: Key
    right: tuple[int, ...]


def main() -> None:
    counts: dict[Key, int] = {}
    for key in [Key(1, "a"), Key(2, "b"), Key(1, "a", "again")]:
        counts[key] = counts.get(key, 0) + 1
    print(counts, Key(2, "b") in counts, Key(3, "b") in counts)
    print(hash(Key(1, "a", "x")) == hash((1, "a")), len({Pair(Key(1, "a"), (1, 2)), Pair(Key(1, "a"), (1, 2))}))


if __name__ == "__main__":
    main()
