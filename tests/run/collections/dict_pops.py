def mixed(seed: int, n: int) -> list[int]:
    out: list[int] = []
    r = seed
    for _ in range(n):
        r = (r * 1103515245 + 12345) % 2147483648
        out.append(r % (n // 2))
    return out


def lengths(d: dict[str, list[int]]) -> int:
    total = 0
    for k, v in d.items():
        total += len(k) * len(v)
    return total


def lists() -> None:
    d: dict[str, list[int]] = {}
    for i in range(40):
        d[str(i)] = [i, i * i]
    for i in range(0, 40, 3):
        del d[str(i)]
    print(d, len(d), lengths(d))
    print(d.pop("4"), d.pop("5"), "4" in d, "7" in d, len(d))
    for k in d:
        print(k, end=" ")
    print()
    for v in d.values():
        print(v[0], end=" ")
    print()
    d["4"] = [4]
    d["0"] = []
    print(sorted(d), len(d), d["4"], d["0"])


def counted() -> None:
    counts: dict[int, int] = {}
    for x in mixed(7, 90):
        if x in counts and counts[x] % 3 == 2:
            counts.pop(x)
        else:
            counts[x] = counts.get(x, 0) + 1
    copied = counts.copy()
    print(len(counts), counts == copied, sorted(counts)[:8])
    print(counts)
    for x in mixed(3, 140):
        if x in copied:
            del copied[x]
    print(copied, len(copied), copied == {}, counts == copied)
    if not copied:
        copied[5] = 1
    print(copied, bool(copied))


def reordered() -> None:
    order: dict[int, str] = {}
    for i in range(20):
        order[i] = "v" + str(i)
        if i % 2 == 1:
            order.pop(i - 1)
    for i in range(20, 26):
        order[i % 7] = "w"
    print(order, len(order))
    gone: dict[str, int] = {"a": 1, "b": 2}
    gone.pop("a")
    del gone["b"]
    print(gone, len(gone), bool(gone), gone == {})
    gone["c"] = 3
    print(gone, sorted(gone))


def main() -> None:
    lists()
    counted()
    reordered()


if __name__ == "__main__":
    main()
