from dataclasses import dataclass
from enum import Flag
from fractions import Fraction


class Need(Flag):
    A = 1
    B = 2
    C = 4

    @property
    def many(self) -> bool:
        return sum(1 for _ in self) > 1


@dataclass(frozen=True, order=True)
class Key:
    name: str
    n: int


@dataclass(frozen=True)
class Rule:
    need: Need
    names: tuple[str, ...]


def merged(needs: list[Need]) -> Need:
    total = Need(0)
    for n in needs:
        total |= n
    return total


def swap(a: Need, b: Need) -> tuple[Need, Need]:
    return b, a


def main() -> None:
    rules = [Rule(Need.A | Need.B, ("x",)), Rule(Need.C, ())]
    by_need = {r.need: r for r in rules}
    print(by_need[Need.B | Need.A].names, Need.C in by_need, sorted(by_need, key=lambda n: n.value, reverse=True))
    seen: set[tuple[Need, int]] = set()
    for r in rules:
        seen.add((r.need, r.need.value))
    print(len(seen), (Need.C, 4) in seen, merged([r.need for r in rules]), merged([]).many, merged(list(by_need)).many)
    print(swap(Need.A, Need.B), max(rules, key=lambda r: r.need.value).need, list(Need), len(Need))
    counts: dict[Need, int] = {}
    for n in Need.A | Need.C:
        counts[n] = counts.get(n, 0) + 1
    print(counts, Need.A | Need.C in counts, [k.name for k in counts])
    low, high = Key("a", 1), Key("b", 0)
    print(low < Key("a", 2) < high, Key("a", 2) > low >= Key("a", 1), Fraction(1, 3) < 0.5 < Fraction(2, 3))
    a = b = Need.B
    a |= Need.C
    print(a, b, a & b, a ^ b, not (a & Need.A), f"{b!r:>12}|{b.name}")


if __name__ == "__main__":
    main()
