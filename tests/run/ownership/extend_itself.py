from dataclasses import dataclass


@dataclass
class Bag:
    items: list[int]
    seen: set[int]


def main() -> None:
    xs = [1, 2]
    xs.extend(xs)
    xs += xs
    print(xs)
    b = Bag([3], {4, 5})
    b.items.extend(b.items)
    b.seen.update(b.seen)
    print(b.items, b.seen)
    s = {1, 2, 3}
    s.update(s, {9})
    s.intersection_update(s)
    print(s)
    s.symmetric_difference_update(s)
    print(s)
    t = {7, 8}
    t.difference_update(t)
    print(t)


if __name__ == "__main__":
    main()
