from collections import Counter, OrderedDict, defaultdict


def main() -> None:
    counts = Counter("a")
    groups: defaultdict[str, list[int]] = defaultdict(list)
    ordered: OrderedDict[str, int] = OrderedDict()
    print(counts.popitem())
    try:
        print(counts.popitem())
    except KeyError as e:
        print("Counter", e)
    try:
        print(groups.popitem())
    except KeyError as e:
        print("defaultdict", e)
    try:
        print(ordered.popitem())
    except KeyError as e:
        print("OrderedDict", e)


if __name__ == "__main__":
    main()
