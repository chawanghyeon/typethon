from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int


def evens(n: int) -> list[int]:
    out = []
    for i in range(n):
        if i % 2 == 0:
            out.append(i)
    return out


def main() -> None:
    print(evens(9))
    words = []
    for w in "the quick brown fox".split():
        words.append(w.replace("o", "0"))
    print(" ".join(words))
    points = []
    points.append(Point(1, 2))
    points.append(Point(3, 4))
    print(sum(p.x + p.y for p in points))
    counts = {}
    counts["a"] = 1
    for ch in "banana":
        if ch in counts:
            counts[ch] += 1
        else:
            counts[ch] = 1
    print(counts)
    groups = {}
    groups[1] = [10]
    groups[1].append(11)
    groups[2] = [20]
    print(groups)
    flags = []
    flags.append(len(words) > 3)
    print(flags)


if __name__ == "__main__":
    main()
