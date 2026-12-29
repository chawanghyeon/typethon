import re
from collections import defaultdict

FAILED = re.compile(r"Failed (\w+) for (\w+) from (\S+)")


def failures(lines: list[str]):
    by_source = defaultdict(set)
    counts = {}
    for e in lines:
        m = FAILED.search(e)
        if m:
            by_source[m.group(3)].add(m.group(2))
            counts[m.group(3)] = counts.get(m.group(3), 0) + 1
    return {k: sorted(v) for k, v in by_source.items()}, counts


def main() -> None:
    print(failures(["Failed password for root from 1.2.3.4", "x"]))


if __name__ == "__main__":
    main()
