import heapq
from collections import defaultdict


class Planner:
    def __init__(self, shows):
        self.shows = shows
        self.chosen = {show: [] for show in shows}
        self.seen = {show: set() for show in shows}

    def hours(self, name):
        return sum(1.5 for show in self.shows if name in self.chosen[show])

    def give(self, show, name):
        self.chosen[show].append(name)
        self.seen[show].add(len(name))

    def order(self, names):
        heap = []
        for i, name in enumerate(names):
            heapq.heappush(heap, (self.hours(name), i))
        while heap:
            _, i = heapq.heappop(heap)
            yield names[i]


def local(words):
    by = {w[0]: [] for w in words}
    for w in words:
        by[w[0]].append(w)
    counts = {w: 0 for w in words}
    for w in words:
        counts[w] += 1
    return by, counts


def main():
    p = Planner(["mon", "tue"])
    p.give("mon", "ana")
    p.give("tue", "ana")
    p.give("tue", "bob")
    print(list(p.order(["ana", "bob", "cy"])), p.chosen, p.seen)
    print(local(["ab", "ac", "b", "b"]))


if __name__ == "__main__":
    main()
