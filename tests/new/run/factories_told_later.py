from collections import defaultdict
from collections.abc import Callable


def keep(make: Callable[[], dict[str, int]]) -> int:
    return len(make())


def main() -> None:
    s = {"a": 1, "b": 3}
    print(max(s, key=s.get), sorted(s, key=s.get, reverse=True))
    print(keep(lambda: {}), keep(lambda: {"a": 1}))
    f: Callable[[], list[str]] = lambda: []
    print(f())
    seen = defaultdict(lambda: {})
    seen["a"]["b"] = 1
    print(dict(seen))
    rows = defaultdict(lambda: defaultdict(list))
    rows["a"]["b"].append(1.5)
    print(rows["a"]["b"])


if __name__ == "__main__":
    main()
