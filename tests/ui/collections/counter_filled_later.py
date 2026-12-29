from collections import Counter, defaultdict


class Graph:
    def __init__(self) -> None:
        self.outside = defaultdict(int)


def explode(bom: dict[str, dict[str, int]], name: str, count: int = 1) -> Counter[str]:
    if name not in bom:
        return Counter({name: count})
    total = Counter()
    for part, n in bom[name].items():
        total.update(explode(bom, part, n * count))
    return total


def letters(words: list[str]) -> list[tuple[str, int]]:
    total = Counter()
    for word in words:
        total.update(word)
    return total.most_common(1)


def main() -> None:
    graph = Graph()
    for name in ["re", "os", "re"]:
        graph.outside[name] += 1
    print(explode({"car": {"wheel": 4}, "wheel": {"bolt": 5}}, "car"), letters(["ab", "b"]), graph.outside["re"])


if __name__ == "__main__":
    main()
