import json
from collections import defaultdict


def by_name(entries: list[tuple[str, float]]):
    groups = defaultdict(list)
    for name, t in entries:
        groups[name].append((name, t))
    return dict(groups)


def kept(entries: list[tuple[str, float]]):
    out = [[name] for name, _ in entries]
    return list(out)


def loose(samples):
    groups = defaultdict(list)
    for name, second, value in samples:
        groups[name].append((second, float(value)))
    return dict(groups)


def main() -> None:
    e = [("a", 1.0), ("b", 2.0), ("a", 3.0)]
    print(by_name(e), kept(e), loose(json.loads('[["a", 1, 2.5]]')))


if __name__ == "__main__":
    main()
