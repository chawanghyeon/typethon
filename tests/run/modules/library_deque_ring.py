from collections import deque
from dataclasses import dataclass


@dataclass
class Step:
    n: int
    note: str


def queue_work() -> None:
    queue: deque[int] = deque()
    total = 0
    for i in range(2000):
        queue.append(i)
        if i % 3 == 0:
            total += queue.popleft()
    print(len(queue), total, queue[0], queue[-1], queue[len(queue) // 2])
    while len(queue) > 1000:
        queue.popleft()
    print(len(queue), queue[0], queue[-1])
    mixed: deque[int] = deque([1, 2, 3, 4, 5, 6, 7])
    for i in range(12):
        if i % 2 == 0:
            head = mixed.popleft()
            mixed.append(head * 10)
        else:
            tail = mixed.pop()
            mixed.appendleft(tail + 1)
    print(mixed, mixed[0], mixed[3], mixed[-1], mixed[-7])


def rotations() -> None:
    ring: deque[str] = deque(["a", "b", "c", "d", "e"])
    ring.rotate(2)
    print(ring)
    ring.rotate(-1)
    print(ring)
    ring.rotate(12)
    print(ring)
    ring.rotate(-12)
    print(ring)
    ring.rotate(0)
    ring.rotate(5)
    print(ring, [x for x in ring][::-1])
    ring.reverse()
    ring.extendleft(["x", "y"])
    ring.extend(["p", "q"])
    print(ring, len(ring))
    ring.insert(3, "mid")
    ring.insert(-1, "near end")
    ring.insert(0, "head")
    ring.insert(99, "tail")
    ring.insert(-99, "front")
    print(ring)
    ring.remove("mid")
    ring.remove("front")
    del ring[1]
    del ring[-1]
    ring[2] = "two"
    ring[-1] = "last"
    print(ring, ring.index("two"), ring.count("two"), "q" in ring, "zz" in ring)
    print(ring == deque([x for x in ring]), ring == deque(["a"]))
    empty: deque[int] = deque()
    empty.rotate(3)
    print(empty, len(empty), bool(empty))


def limits() -> None:
    window: deque[int] = deque(maxlen=3)
    for i in range(7):
        window.append(i)
        window.appendleft(-i)
    print(window, window.maxlen, len(window))
    window.rotate(1)
    window.extend([10, 11])
    print(window)
    try:
        window.insert(1, 0)
    except IndexError as e:
        print(e)
    print(window.popleft(), window.pop(), window)


def owned() -> None:
    steps: deque[Step] = deque()
    for i in range(5):
        steps.append(Step(i, "step"))
    steps.appendleft(Step(-1, "first"))
    steps.rotate(2)
    print(steps.popleft(), steps.pop(), len(steps))
    steps.rotate(-1)
    print(steps[0], steps[-1])
    rows: deque[list[int]] = deque()
    for i in range(4):
        rows.append([i, i * i])
    rows.rotate(1)
    first = rows.popleft()
    first.append(99)
    print(first, rows)
    rows.reverse()
    print(rows)


def main() -> None:
    queue_work()
    rotations()
    limits()
    owned()


if __name__ == "__main__":
    main()
