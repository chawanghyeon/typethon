from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class V:
    n: int

    def __add__(self, other: "V") -> "V":
        return V(self.n + other.n)


class Tallies:
    def __init__(self) -> None:
        self.counts: Counter[str] = Counter()
        self.sums: defaultdict[str, float] = defaultdict(float)
        self.groups: defaultdict[int, list[str]] = defaultdict(list)
        self.paths: defaultdict[int, defaultdict[int, int]] = defaultdict(lambda: defaultdict(int))
        self.step: int = 0

    def tick(self: inout[Self]) -> int:
        self.step += 1
        print("step", self.step)
        return self.step

    def add(self: inout[Self], word: str) -> None:
        self.counts[word] += 1
        self.counts[word.upper()] += self.tick()
        self.sums[word[0]] += 0.5
        self.groups[len(word)] += [word]
        way = self.tick()
        self.paths[way][len(word)] += self.step

    def width(self, word: str) -> int:
        print("width", word)
        return len(word) + self.step

    def spread(self: inout[Self], word: str) -> None:
        self.paths[self.width(word)][self.width(word)] += self.width(word)
        self.paths[self.tick()][len(word)] += self.tick()
        self.paths[self.tick()][len(word)] = self.step
        self.paths[self.step][self.step] += self.paths[self.step][len(word)]
        self.counts[word * self.tick()] = self.width(word)
        print(self.paths[self.tick()][0], self.paths[self.step - 2][len(word)])


def key(k: str) -> str:
    print("key", k)
    return k


def index(i: int) -> int:
    print("index", i)
    return i


def on_fields() -> None:
    t = Tallies()
    for word in ["to", "be", "to"]:
        t.add(word)
    t.counts[key("be")] -= 3
    t.counts["to"] *= 2
    print(t.counts["to"], t.counts["be"], t.counts["TO"], t.counts["zz"], len(t.counts))
    print(t.sums["t"], t.sums["b"], t.groups[2], t.paths[2][2], len(t.paths))
    t.spread("ab")
    print(len(t.paths), len(t.counts), t.paths[t.step][0])


def on_items() -> None:
    rows: list[Counter[str]] = [Counter("ab"), Counter()]
    rows[index(1)][key("a")] += 4
    rows[1]["a"] += rows[0]["a"]
    rows[0]["b"] -= 1
    print(rows[0]["b"], rows[1]["a"])
    ways: list[defaultdict[int, int]] = [defaultdict(int) for _ in range(3)]
    ways[0][0] = 1
    for i in range(1, 3):
        for total in range(4):
            ways[i][total] += ways[i - 1][total]
            ways[i][total] += max(ways[i - 1][total - i], 0)
    print([ways[2][k] for k in range(4)])
    named: dict[str, defaultdict[str, int]] = {"x": defaultdict(int)}
    named[key("x")][key("y")] += 1
    named["x"]["y"] += named["x"]["z"] + 1
    print(named["x"]["y"], len(named["x"]))


def on_names() -> None:
    counts = Counter("aab")
    counts[key("a")] += index(5)
    counts["abc"[index(1)]] += 1
    pairs: Counter[tuple[int, int]] = Counter()
    for r in range(2):
        pairs[r, r + 1] += 1
        pairs[(index(r), 1)] += 2
    print(counts["a"], counts["b"], pairs[0, 1], pairs[1, 2], pairs[1, 1])
    lengths: defaultdict[int, V] = defaultdict(lambda: V(0))
    for word in ["a", "bb", "cc"]:
        lengths[len(word)] += V(1)
        lengths[index(len(word))].n += 10
    print(lengths[1])
    print(lengths[2])


@dataclass
class K:
    n: int = 1


def fresh() -> K:
    return K(5)


def on_names_of_the_library() -> None:
    made: defaultdict[str, K] = defaultdict(fresh)
    made["a"].n += 1
    print(made["a"])
    print(made["b"])
    nested: defaultdict[str, defaultdict[int, K]] = defaultdict(lambda: defaultdict(K))
    nested["x"][1].n += 2
    print(nested["x"][1])
    print(nested["y"][3])
    lists: defaultdict[str, defaultdict[int, list[V]]] = defaultdict(lambda: defaultdict(list))
    lists["x"][1].append(V(4))
    print(lists["x"][1])
    print(len(nested), len(lists))


def main() -> None:
    on_fields()
    on_items()
    on_names()
    on_names_of_the_library()


if __name__ == "__main__":
    main()
