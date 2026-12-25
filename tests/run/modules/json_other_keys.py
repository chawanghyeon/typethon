import io
import json
from typing import Any


def table() -> dict[int, str]:
    return {10: "ten", 2: "two", -1: "minus"}


def by_group() -> dict[str, dict[int, list[int]]]:
    return {"odd": {3: [1, 3], 1: [1]}, "even": {}}


def typed_tables() -> None:
    names = table()
    print(json.dumps(names), json.dumps(names, sort_keys=True))
    print(json.dumps(names, indent=2))
    flags: dict[bool, int] = {True: 1, False: 0}
    maybe: dict[int | None, str] = {None: "none", 3: "three"}
    print(json.dumps(flags), json.dumps(maybe))
    print(json.dumps(by_group()), json.dumps(by_group(), sort_keys=True))
    deep: dict[int, dict[int, float]] = {1: {2: 0.5}, 0: {}}
    print(json.dumps(deep, sort_keys=True), json.dumps([deep, deep]))
    print(json.dumps({n: n * n for n in range(3)}), json.dumps({1: "a", 2: None}))
    print(json.loads(json.dumps(names)))


def inside_any() -> None:
    data: dict[str, Any] = {"by_id": table(), "groups": by_group(), "count": 3}
    print(data)
    print(json.dumps(data), json.dumps(data, sort_keys=True))
    print(data["by_id"][10], 2 in data["by_id"], 5 in data["by_id"], len(data["by_id"]))
    for key in data["by_id"]:
        print(key)
    try:
        print(data["by_id"][99])
    except KeyError as err:
        print("missing", err)
    data["by_id"][7] = "seven"
    data["by_id"][2] = "TWO"
    print(json.dumps(data["by_id"], indent=1))


def to_file() -> None:
    out = io.StringIO()
    json.dump(table(), out)
    json.dump({"rows": table()}, out, indent=2, sort_keys=True)
    print(out.getvalue())


def main() -> None:
    typed_tables()
    inside_any()
    to_file()


if __name__ == "__main__":
    main()
