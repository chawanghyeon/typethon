from dataclasses import dataclass


@dataclass
class Job:
    name: str
    sizes: list[int]


def breadth_first(edges: dict[int, list[int]], start: int) -> list[int]:
    seen = {start}
    queue = [start]
    order: list[int] = []
    while queue:
        node = queue.pop(0)
        if node not in edges:
            continue
        order.append(node)
        for other in edges[node]:
            if other not in seen:
                seen.add(other)
                queue.append(other)
    return order


def texts() -> None:
    xs = [f"item {i}" for i in range(20)]
    for round_ in range(40):
        first = xs.pop(0)
        xs.append(first + "!")
        if round_ % 7 == 0:
            xs.insert(0, f"front {round_}")
            xs.insert(1, f"second {round_}")
        if round_ % 11 == 0:
            xs.insert(len(xs), "last")
            del xs[3]
    print(len(xs), xs[0], xs[-1], xs[5:8], sorted(xs)[:2])
    copied = xs[:]
    xs.reverse()
    print(copied == xs[::-1], tuple(copied)[1], (copied + xs)[-1] == copied[0])
    while len(copied) > 3:
        copied.pop(0)
    copied[1:2] = ["a", "b", "c"]
    copied.extend(xs)
    copied.sort()
    print(copied[:4], len(copied))
    xs.clear()
    xs.append("again")
    print(xs)


def objects() -> None:
    jobs: list[Job] = []
    for i in range(30):
        jobs.insert(0, Job(f"job {i}", [i]))
    done: list[Job] = []
    while len(jobs) > 12:
        done.append(jobs.pop(0))
    jobs[0].sizes.append(7)
    jobs.append(done.pop(0))
    print(jobs[0], jobs[-1].name, done[0].name, len(done))
    flags = [i % 3 == 0 for i in range(12)]
    flags.pop(0)
    flags.insert(0, True)
    print(flags.count(True), flags[:3])


def main() -> None:
    edges = {i: [2 * i, 2 * i + 1] for i in range(1, 1000)}
    order = breadth_first(edges, 1)
    print(len(order), order[:9], order[-1])
    texts()
    objects()
    queue = list(range(100000))
    total = 0
    while queue:
        total += queue.pop(0) % 3
        if total % 1000 == 1:
            queue.append(1)
    print(total)


if __name__ == "__main__":
    main()
