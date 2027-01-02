import heapq
from dataclasses import dataclass


@dataclass(order=True)
class Job:
    rank: int
    name: str


def counted(stop: int) -> list[int]:
    return [(n * 7919) % 101 for n in range(stop)]


def numbers() -> None:
    heap = counted(20)
    heapq.heapify(heap)
    print(heap)
    heapq.heappush(heap, 3)
    print(heapq.heappop(heap), heapq.heapreplace(heap, 50), heapq.heappushpop(heap, -1), heap)
    print([heapq.heappop(heap) for _ in range(len(heap))], heap)
    try:
        heapq.heappop(heap)
    except IndexError as error:
        print(error)


def objects() -> None:
    jobs: list[Job] = []
    for rank, name in [(3, "c"), (1, "a"), (2, "b"), (1, "A")]:
        heapq.heappush(jobs, Job(rank, name))
    print(heapq.heapreplace(jobs, Job(0, "z")))
    while jobs:
        job = heapq.heappop(jobs)
        print(job.rank, job.name)
    pairs: list[tuple[float, str]] = []
    heapq.heappush(pairs, (1.5, "x"))
    heapq.heappush(pairs, (0.5, "y"))
    print(heapq.heappop(pairs), pairs)


def picked() -> None:
    values = counted(12)
    words = ["pear", "fig", "banana", "kiwi"]
    print(heapq.nsmallest(3, values), heapq.nlargest(3, values), heapq.nlargest(0, values))
    print(heapq.nsmallest(2, words, key=len), heapq.nlargest(2, words, len))
    print(heapq.nlargest(1, {"a": 1, "b": 5}.items(), key=lambda pair: pair[1]))


def merged() -> None:
    print(list(heapq.merge([1, 4, 9], [2, 3, 10, 11])), list(heapq.merge([], [1])), list(heapq.merge([1, 5], [])))
    print(list(heapq.merge([1, 4], [2], [0, 7])), list(heapq.merge([5, 1], [4], reverse=True)))
    print(list(heapq.merge(["a", "ccc"], ["bb"], key=len)))
    for n in heapq.merge((n * 2 for n in range(3)), range(3)):
        print(n, end=" ")
    print()


def main() -> None:
    numbers()
    objects()
    picked()
    merged()


if __name__ == "__main__":
    main()
