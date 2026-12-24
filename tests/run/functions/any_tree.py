import json
from typing import Any


def grown(count: int) -> Any:
    made: Any = {}
    for i in range(count):
        made[f"a key that is longer than a word {i}"] = i
        made[str(i)] = [i, i / 4]
    return made


def main() -> None:
    held = grown(12)
    for i in range(0, 12, 2):
        del held[str(i)]
    held["3"] = "changed"
    held["new"] = {"inner": {"deep": [1, 2, 3]}}
    print(len(held), "4" in held, "5" in held, held["5"], held["a key that is longer than a word 7"])
    for i in range(12):
        held[str(i)] = None
    print(held)
    first = json.loads('{"list": [1, 2, 3], "twice": 1, "twice": 2, "big": 123456789012345678901234567890}')
    second = json.loads(json.dumps(first))
    second["list"] = [0]
    second["twice"] = first["big"]
    print(first, second, first == second)
    numbers: dict[str, list[float]] = {"x": [1.5, 2.0], "y": []}
    outer: Any = {"numbers": numbers, "none": None, "flag": True}
    back: dict[str, list[float]] = outer["numbers"]
    print(outer, back, json.dumps(outer, sort_keys=True))
    total = 0
    items = json.loads(json.dumps({str(i): {"v": [i, i + 1]} for i in range(3000)}))
    for i in range(3000):
        pair: list[int] = items[str(i)]["v"]
        total += pair[1]
    print(total)


if __name__ == "__main__":
    main()
