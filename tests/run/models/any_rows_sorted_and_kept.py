import json
from typing import Any


def ranked(rows: list[Any]) -> list[Any]:
    return sorted(rows, key=lambda r: int(r["n"]), reverse=True)


def main() -> None:
    data = json.loads('{"a": ["x", "b"], "rows": [{"n": 1, "t": [2]}, {"n": 5, "t": []}]}')
    names = [x for x in data["a"]]
    kept = {"names": sorted(names)}
    print(kept, names)
    rows: list[Any] = data["rows"]
    top = ranked(rows)
    print(top, rows)
    by_n = sorted(rows, key=lambda r: int(r["n"]))
    for r in by_n:
        print(int(r["n"]))
    out = {"rows": by_n}
    print(json.dumps(out))
    mine: dict[str, list[Any]] = {"x": sorted(rows, key=lambda r: -int(r["n"]))}
    print(mine)


if __name__ == "__main__":
    main()
