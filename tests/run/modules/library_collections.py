from collections import Counter, OrderedDict, deque
from dataclasses import dataclass


@dataclass
class Job:
    name: str
    cost: int


def deque_ends() -> None:
    queue: deque[int] = deque()
    queue.append(1)
    queue.append(2)
    queue.appendleft(0)
    queue.extend([3, 4])
    queue.extendleft([-1, -2])
    print(queue, len(queue), queue[0], queue[-1], 3 in queue, 9 in queue)
    print(queue.popleft(), queue.pop(), queue.popleft())
    queue.rotate(1)
    print(queue)
    queue.rotate(-2)
    print(queue, queue.count(3), queue.index(3))
    queue[0] = 42
    del queue[1]
    queue.insert(1, 7)
    queue.remove(7)
    queue.reverse()
    print(queue, [x * 2 for x in queue])
    for x in queue:
        print(x)
    try:
        print(queue[99])
    except IndexError as e:
        print(e)
    same = deque([1, 2, 3])
    other = deque([1, 2, 3])
    print(same == other, same == deque([3]))


def deque_limits() -> None:
    window: deque[str] = deque(["a", "b"], 3)
    window.append("c")
    window.append("d")
    window.appendleft("z")
    print(window.maxlen, window)
    print(window.popleft(), window.pop())
    nothing: deque[int] = deque()
    print(deque([1, 2, 3], maxlen=2), deque([1, 2], maxlen=0), nothing)
    window.clear()
    try:
        window.pop()
    except IndexError as e:
        print(e)
    try:
        window.popleft()
    except IndexError as e:
        print(e)


def deque_owned() -> None:
    jobs: deque[Job] = deque()
    jobs.append(Job("build", 3))
    jobs.appendleft(Job("fetch", 1))
    rows: deque[list[int]] = deque()
    rows.append([1, 2])
    rows.appendleft([3])
    first = rows.popleft()
    first.append(4)
    print(jobs, first, rows)
    print(jobs.popleft().name)


def counters() -> None:
    words = Counter(["b", "a", "b", "c", "b", "a"])
    print(words, words["b"], words["zz"], len(words), "a" in words, "zz" in words)
    print(words.most_common(), words.most_common(2), words.total())
    words.update(["c", "c", "c"])
    words.subtract(["b"])
    words["q"] += 2
    words["a"] = 10
    del words["c"]
    del words["missing"]
    print(words.most_common(1), list(words.elements()), words)
    for key in words:
        print(key, words[key])
    for key, n in words.items():
        print(key, n)
    print(sum(words.values()), list(words.keys()), words.get("a"), words.get("zz"), words.get("zz", 5))
    print(words + Counter(["a", "x"]), words - Counter(["a", "a", "x"]), words == Counter(["a"]))
    blank: Counter[str] = Counter()
    print(blank, Counter([1, 1, 2]))


def ordered_dicts() -> None:
    ordered: OrderedDict[str, int] = OrderedDict()
    ordered["x"] = 1
    ordered["y"] = 2
    ordered["z"] = 3
    print(ordered, len(ordered), ordered["y"], "x" in ordered, ordered.get("w"))
    ordered.move_to_end("x")
    print(list(ordered.items()), list(ordered.keys()), list(ordered.values()))
    ordered.move_to_end("z", last=False)
    print(ordered.popitem())
    print(ordered.popitem(last=False))
    print(ordered)
    ordered.setdefault("n", 0)
    del ordered["n"]
    for name in ordered:
        print(name)
    try:
        print(ordered["gone"])
    except KeyError as e:
        print("missing", e)


def main() -> None:
    deque_ends()
    deque_limits()
    deque_owned()
    counters()
    ordered_dicts()


if __name__ == "__main__":
    main()
