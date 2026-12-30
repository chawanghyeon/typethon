from collections import defaultdict, deque


class Desk:
    def __init__(self):
        self.holds = defaultdict(deque)

    def hold(self, item, reader):
        self.holds[item].append(reader)
        return len(self.holds[item])

    def back(self, item):
        if self.holds[item]:
            return self.holds[item].popleft()
        return None


def main():
    d = Desk()
    print(d.hold("a", "x"), d.hold("a", "y"), d.back("a"), d.back("b"))
    print({item: list(queue) for item, queue in d.holds.items() if queue})
    seen = defaultdict(deque)
    seen["k"].append(1)
    print(list(seen["k"]))


if __name__ == "__main__":
    main()
