import os
from collections import defaultdict


def group(paths: list[str]) -> defaultdict[str, list[str]]:
    groups = defaultdict(list)
    for p in paths:
        ext = os.path.splitext(p)[1] or "(none)"
        groups[ext].append(p)
    return groups


def plain(paths: list[str]) -> defaultdict[str, list[str]]:
    groups = defaultdict(list)
    for p in paths:
        groups[p].append(p)
    return groups


def main() -> None:
    print(group(["a.py"])[".py"], plain(["b"]))


if __name__ == "__main__":
    main()
