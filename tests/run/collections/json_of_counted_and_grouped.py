import json
from collections import Counter, OrderedDict, defaultdict


def main() -> None:
    groups: defaultdict[str, list[int]] = defaultdict(list)
    groups["b"].append(1)
    counts = Counter(["x", "y", "x"])
    ordered: OrderedDict[str, int] = OrderedDict()
    ordered["k"] = 2
    print(json.dumps(groups), json.dumps(counts, indent=1), json.dumps(ordered, sort_keys=True), groups["b"])


if __name__ == "__main__":
    main()
