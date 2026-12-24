import copy
from collections import defaultdict


def main() -> None:
    groups: defaultdict[str, list[int]] = defaultdict(list)
    groups["a"].append(1)
    d = {"a": [1]}
    print(sorted(copy.deepcopy(groups).items()))
    print(sorted(copy.deepcopy(d).items()))
    y = sorted(copy.deepcopy(d).items())
    print(y)


if __name__ == "__main__":
    main()
