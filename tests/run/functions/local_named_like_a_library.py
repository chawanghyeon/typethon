import json
import math


def labels(date: str, auto: bool, count: int) -> str:
    time = date + "T00:00"
    random = count * 2
    string = "auto" if auto else "manual"
    copy = [time, string]
    copy.append(str(random))
    return " ".join(copy)


def area(field: float) -> float:
    sleep = field * field
    return math.pi * sleep


def total(items: list[int]) -> int:
    reduce = 0
    for sys in items:
        reduce += sys
    os = [n + 1 for n in items]
    return reduce + len(os)


def main() -> None:
    print(labels("2026-01-02", True, 3))
    print(round(area(2.0), 3))
    print(total([1, 2, 3]))
    json_text = json.dumps({"a": 1})
    print(json_text)
    replace = "abc".replace("b", "-")
    print(replace)


if __name__ == "__main__":
    main()
