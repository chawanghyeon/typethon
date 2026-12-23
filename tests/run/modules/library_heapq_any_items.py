from heapq import heapify, heappop, heappush, heappushpop, heapreplace, merge, nlargest, nsmallest


class Job:
    def __init__(self, cost: int, name: str) -> None:
        self.cost: int = cost
        self.name: str = name

    def __lt__(self, other: "Job") -> bool:
        return self.cost < other.cost

    def __repr__(self) -> str:
        return f"{self.name}:{self.cost}"


def by_length(word: str) -> int:
    return len(word)


def tuples() -> None:
    queue: list[tuple[int, str]] = []
    for item in [(5, "e"), (1, "a"), (3, "c"), (1, "b"), (4, "d"), (2, "z")]:
        heappush(queue, item)
    print(queue)
    print(heappushpop(queue, (0, "first")), heappushpop(queue, (9, "last")))
    print(heapreplace(queue, (2, "again")))
    ordered: list[tuple[int, str]] = []
    while queue:
        ordered.append(heappop(queue))
    print(ordered)
    pairs = [(3, 1.5), (1, 2.5), (2, 0.5)]
    heapify(pairs)
    print(pairs)
    smallest = heappop(pairs)
    print(smallest, pairs)


def words() -> None:
    names = ["pear", "fig", "apple", "kiwi", "date"]
    heapify(names)
    print(names)
    heappush(names, "banana")
    print(heappop(names), heappop(names), names)
    print(nsmallest(2, ["pear", "fig", "apple"]), nlargest(2, ["pear", "fig", "apple"]))
    print(nsmallest(2, ["pear", "fig", "apple", "kiwi"], key=by_length), nlargest(2, [4, 1, 9, 6], key=lambda n: -n))
    print(nlargest(2, [(1, "b"), (2, "a"), (2, "c")]), nsmallest(3, [2.5, 0.5, 1.5, 3.5]))
    print(nsmallest(1, ["b", "a"]), nlargest(1, ["b", "a"]), nsmallest(0, ["a"]))


def jobs() -> None:
    pending: list[Job] = []
    heappush(pending, Job(5, "deploy"))
    heappush(pending, Job(2, "build"))
    heappush(pending, Job(9, "notify"))
    heappush(pending, Job(1, "fetch"))
    print(pending)
    first = heappop(pending)
    print(first, pending)
    old = heappushpop(pending, Job(7, "test"))
    print(old, pending)
    replaced = heapreplace(pending, Job(3, "lint"))
    print(replaced, pending)
    while pending:
        print(heappop(pending))
    try:
        heappop(pending)
    except IndexError as e:
        print(e)


def merged() -> None:
    print(list(merge([1, 4, 9], [2, 3, 10, 11])), list(merge(["a", "c"], ["b", "d", "e"])))
    none: list[int] = []
    print(list(merge([(1, "x"), (3, "y")], [(1, "w"), (2, "z")])), list(merge(none, [5, 6])), list(merge([1, 2], none)))
    print(list(merge([3, 1, 2], [2, 0])))


def main() -> None:
    tuples()
    words()
    jobs()
    merged()


if __name__ == "__main__":
    main()
