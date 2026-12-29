from collections import Counter, OrderedDict, defaultdict, deque


class Store:
    def __init__(self, size):
        self.size = size
        self.entries = OrderedDict()
        self.edges = defaultdict(set)
        self.rows = defaultdict(list)
        self.outside = defaultdict(int)
        self.seen = Counter()
        self.recent = deque()

    def put(self, name: str, n: int):
        if name in self.entries:
            self.entries.move_to_end(name)
        self.entries[name] = n
        self.edges[name].add(n)
        self.rows[n].append(name)
        self.outside[name] += n
        self.seen[name] += 1
        self.recent.append(name)
        while len(self.entries) > self.size:
            self.entries.popitem(last=False)

    def get(self, name: str):
        return self.entries[name] if name in self.entries else -1


def main():
    s = Store(2)
    for i, name in enumerate(["a", "b", "c", "a"]):
        s.put(name, i)
    print(s.entries, dict(s.rows), sorted(s.edges["a"]), s.outside["a"], s.seen, s.recent, s.get("b"))


if __name__ == "__main__":
    main()
