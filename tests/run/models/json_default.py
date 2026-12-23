import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID


@dataclass
class Point:
    x: int
    y: int


@dataclass
class Task:
    name: str
    due: date | None


def as_list(p: Point) -> list[int]:
    return [p.x, p.y]


def shown(value: Any) -> str:  # noqa: ANN401
    return json.dumps(value, ensure_ascii=False, default=str)


def main() -> None:
    when = datetime(2024, 1, 2, 3, 4, 5)
    key = UUID("12345678123456781234567812345678")
    print(json.dumps({"when": when, "id": key, "n": 1, "price": Decimal("1.50")}, default=str))
    print(json.dumps([when.date(), timedelta(days=2), "text", None, 1.5], default=str), json.dumps(when, default=str))
    print(json.dumps({"in": {"deep": [Path("/tmp") / "x", True]}}, default=str, indent=2, sort_keys=True))
    print(json.dumps([Point(1, 2), Point(3, 4)], default=as_list), json.dumps(Point(5, 6), default=as_list))
    tasks = [Task("a", date(2024, 5, 6)), Task("b", None)]
    print(json.dumps([{"name": t.name, "due": t.due} for t in tasks], default=str, separators=(",", ":")))
    print(json.dumps({t.name: t.due for t in tasks}, default=str))
    print(json.dumps({"set": {3}}, default=list), json.dumps({"b": {5, 4}}, default=sorted))
    print(json.dumps({"raw": b"ab"}, default=repr))
    print(shown({"é": [1, None]}), shown("x"), json.dumps([1, 2], default=None))


if __name__ == "__main__":
    main()
