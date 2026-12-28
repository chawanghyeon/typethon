import copy
from collections import OrderedDict, defaultdict, deque


def level() -> int:
    return 7


def tables() -> None:
    totals: defaultdict[str, int] = defaultdict(int)
    totals["red"] += 8
    before = totals.copy()
    totals["red"] += 10
    before["green"] += 1
    print(before, totals)
    print(before == totals, len(before), len(totals))
    levels: defaultdict[str, int] = defaultdict(level)
    levels["a"] += 1
    others = levels.copy()
    a, b = others["a"], others["b"]
    print(a, b, len(others), len(levels))


def queues() -> None:
    last: deque[int] = deque([1, 2, 3], maxlen=3)
    twin = last.copy()
    twin.append(4)
    print(last, twin, twin.maxlen)
    plain: deque[str] = deque(["a"])
    print(plain.copy(), plain.copy() == plain)


def whole() -> None:
    groups: defaultdict[str, list[int]] = defaultdict(list)
    groups["a"].append(1)
    apart = copy.deepcopy(groups)
    apart["a"].append(2)
    apart["b"].append(3)
    print(groups, apart)
    order: OrderedDict[str, int] = OrderedDict([("x", 1)])
    print(order.copy())


def main() -> None:
    tables()
    queues()
    whole()


if __name__ == "__main__":
    main()
