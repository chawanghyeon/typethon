import json
from typing import Any


def sent(params: dict[str, Any], rows: list[Any]) -> dict[str, Any]:
    whole = {"module": "a", **params}
    whole["z"] = 1
    copied = dict(params)
    copied["x"] = [1]
    again = params.copy()
    again.update(copied)
    joined = params | {"q": 1}
    print(whole, copied, again, joined)
    listed = list(rows)
    listed.append("n")
    more = [*rows, 1]
    more.extend(rows)
    print(listed, more, rows[:1], rows + listed)
    first = rows[1:]
    first.append(2)
    print(first)
    return dict(params)


def main() -> None:
    d: dict[str, Any] = json.loads('{"a": {"b": 1}, "c": [1]}')
    e = sent(d, [1, {"k": 2}])
    e["n"] = 1
    print(d, e)
    rows: list[Any] = [1, {"k": 2}, "x"]
    rows += [3]
    kept = [r for r in rows if r != 1]
    kept.append(d["a"])
    print(kept, sorted(rows, key=str))
    seen: list[Any] = []
    for key, value in d.items():
        seen.append(value)
        if key == "c":
            e[key] = value
    print(seen, e)


if __name__ == "__main__":
    main()
