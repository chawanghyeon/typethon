def drained(n: int) -> int:
    d = {i: i * 2 for i in range(n)}
    total = 0
    while d:
        key, value = d.popitem()
        total += key ^ value
    d[5] = 6
    print(d, len(d), 5 in d, n - 1 in d)
    return total


def stacked(rounds: int) -> None:
    d = {i: str(i) for i in range(5)}
    total = 0
    for i in range(rounds):
        d[1000 + i * 8] = str(i)
        key, value = d.popitem()
        total += key + len(value)
    print(total, d, 1000 in d)


def holed() -> None:
    d = {i: "v" * 12 + str(i) for i in range(12)}
    for i in (3, 10, 11):
        del d[i]
    print(d.popitem(), len(d), 9 in d, 8 in d)
    d[10] = "again"
    d[3] = "back"
    print(d.popitem(), d.popitem(), d.popitem(), list(d))
    while len(d) > 1:
        d.popitem()
    for i in range(20, 26):
        d[i] = "new" + str(i)
    print(d, d.get(22), 7 in d, d == {0: "v" * 12 + "0", **{i: "new" + str(i) for i in range(20, 26)}})


def main() -> None:
    print(drained(400000))
    stacked(100000)
    holed()


if __name__ == "__main__":
    main()
