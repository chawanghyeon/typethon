import csv
import io
import json
from dataclasses import asdict, dataclass
from typing import Any, NamedTuple, TypedDict


class Row(TypedDict, total=False):
    id: int
    name: str


@dataclass
class P:
    a: int
    b: str


class N(NamedTuple):
    a: int
    b: str | None


def main() -> None:
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=["id", "name"], lineterminator="\n", restval="-")
    w.writeheader()
    rows: list[Row] = [{"id": 1, "name": "a"}, {"id": 2}]
    for r in rows:
        w.writerow(r)
    w.writerows(rows)
    base = {"id": 7}
    w.writerow({**base})
    w.writerow({"id": 3, "name": None})
    data: Any = json.loads('[{"id": 4, "name": null}, {"id": 5, "name": "x"}]')
    for d in data:
        w.writerow(d)
    w.writerows(data)
    v = csv.DictWriter(out, ["a", "b"], lineterminator="\n")
    v.writerow(asdict(P(1, "z")))
    x = csv.writer(out, lineterminator="\n")
    x.writerow(N(1, None))
    x.writerows([N(1, None), N(2, "b")])
    x.writerow(data[0].values())
    x.writerow(str(i) for i in range(3))
    x.writerow(range(3))
    x.writerow(["k", 1, 2.5, None, True])
    x.writerows({"a": 1, "b": 2}.items())
    x.writerow({"p": 1, "q": 2})
    print(out.getvalue())


if __name__ == "__main__":
    main()
