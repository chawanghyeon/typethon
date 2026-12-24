import json
from typing import Any


def main() -> None:
    x: Any = json.loads('{"b": 3, "a": 4}')
    d: dict[str, Any] = {"k": json.loads('{"b": 3, "a": 4}'), "b": 1}
    e: dict[str, int] = {"k": 1, "b": 2}
    for k, v in x.items():
        print(k, v)
    print(list(x.keys()), sorted(x.keys()), len(x.values()), "a" in x.keys(), sorted(set(x.keys())))
    print([k for k in x.keys()], {k: v for k, v in x.items()}, ", ".join(x.keys()), list(x.values()), tuple(x.keys()))
    for i, (k, v) in enumerate(x.items()):
        print(i, k, v)
    for i, k in enumerate(d["k"].items()):
        print(i, k)
    for a, b in zip(x.keys(), x.values(), strict=True):
        print(a, b)
    print(dict(x.items()), max(x.keys()), any(v == 3 for v in x.values()), sum(int(v) for v in x.values()))
    print(len(e.values()), ", ".join(e.keys()), list(e.items()), dict(e.items()), max(e.values()), sum(e.values()))
    print(next(iter(x.keys())), next(iter(e.keys())), [*x.keys()], [*e.keys()], 2 in e.values())


if __name__ == "__main__":
    main()
