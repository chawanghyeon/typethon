import csv
import io
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, TypedDict


class Item(TypedDict):
    id: int
    name: str


@dataclass
class Sale:
    place: str
    total: float


def sales(text: str) -> list[Sale]:
    found: list[Sale] = []
    for row in csv.DictReader(io.StringIO(text)):
        found.append(Sale(place=row["place"], total=float(row["total"])))
    return found


def lines() -> Iterator[str]:
    yield "a;'b"
    yield "c;d'\n"
    yield "\n"
    yield "é;x\\;y\n"


def read_by_hand() -> None:
    rows = csv.reader(["name,age", 'Ann,"3,4"'])
    print(next(rows), rows.line_num)
    print(next(rows), rows.line_num)
    print(next(rows, None))
    for row in csv.reader(lines(), delimiter=";", quotechar="'", escapechar="\\"):
        print(row)
    table = csv.DictReader(io.StringIO("1,2\n\n3\n"), fieldnames=["a", "b"], restval="-")
    for one in table:
        print(one, table.line_num)
    print(table.fieldnames)


def write_rows() -> None:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    print(writer.writerow(["plain", 'say "hi"', "a,b", "two\nlines"]))
    writer.writerow((1, 2.5, None, True, "x"))
    writer.writerows([[1, 2], [3, 4]])
    writer.writerow([""])
    print(out.getvalue())


def write_tables() -> None:
    out = io.StringIO()
    table = csv.DictWriter(out, lineterminator="\n", restval="-", fieldnames=["id", "name"])
    table.writeheader()
    table.writerow({"name": "Ann", "id": "1"})
    item: Item = {"id": 2, "name": "Bo"}
    table.writerow(item)
    loose: Any = {"id": 3}
    table.writerow(loose)
    table.writerows([{"id": 4, "name": "Cy"}, {"id": 5, "name": "Di"}])
    print(out.getvalue())
    strict = csv.DictWriter(io.StringIO(), ["id"])
    try:
        strict.writerow({"id": 1, "age": 2})
    except ValueError as error:
        print(error)


def use_dialects() -> None:
    csv.register_dialect("bars", delimiter="|", quoting=csv.QUOTE_ALL, lineterminator="\n")
    out = io.StringIO()
    csv.writer(out, "bars").writerow(["a", 1])
    print(out.getvalue(), end="")
    print(list(csv.reader(['"a"|"1"'], "bars")), csv.list_dialects())
    csv.unregister_dialect("bars")
    try:
        csv.get_dialect("bars")
    except csv.Error as error:
        print(error)
    try:
        list(csv.reader(['"a"b'], strict=True))
    except csv.Error as error:
        print(error)


def main() -> None:
    print(sales("place,total\nSeoul,1.5\nBusan,2\n"))
    read_by_hand()
    write_rows()
    write_tables()
    use_dialects()


if __name__ == "__main__":
    main()
