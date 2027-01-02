from collections import deque


def main() -> None:
    q: deque[int] = deque()
    for i in range(20):
        q.append(i)
        if i % 3 == 0:
            q.popleft()
    print(q, len(q), q[0], q[-1], 7 in q)
    q.appendleft(100)
    q.rotate(3)
    print(q)
    q.rotate(-5)
    print(q)
    q.reverse()
    print(list(q), sum(q), max(q))
    w = deque(["a", "b"], 3)
    w.append("c")
    w.append("d")
    print(w, w.maxlen, w == deque(["b", "c", "d"]))
    w.extendleft("xy")
    print(w, w.index("x"), w.count("b"))
    w.remove("x")
    w.insert(1, "zz")
    del w[0]
    w[0] += "!"
    print(w)
    rows: deque[list[int]] = deque()
    rows.append([1])
    rows[0].append(2)
    for row in rows:
        row.append(3)
    print(rows, rows.copy())
    e = deque()
    e.append(1.5)
    while e:
        print(e.popleft())
    try:
        e.pop()
    except IndexError as err:
        print(err)
    print(deque(range(5), maxlen=2), deque(x * 2 for x in [1, 2]))


if __name__ == "__main__":
    main()
