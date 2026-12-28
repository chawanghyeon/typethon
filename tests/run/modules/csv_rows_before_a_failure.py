import csv
import io
from collections.abc import Iterator
from typing import Self

from typethon import inout


class Report:
    def __init__(self) -> None:
        self.out: io.StringIO = io.StringIO()
        self.rows: list[list[int]] = [[1, 2], [3, 4]]

    def write(self: inout[Self]) -> str:
        csv.writer(self.out, lineterminator=";").writerows(self.rows)
        return self.out.getvalue()


def extra_key() -> None:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["name", "city"], lineterminator="\n")
    w.writeheader()
    rows = [{"name": "ann", "city": "Oslo"}, {"name": "bob"}, {"name": "cy", "town": "Bern"}, {"name": "dee"}]
    try:
        w.writerows(rows)
    except ValueError as e:
        print("stopped:", e)
    print(repr(buf.getvalue()))


def refused_text() -> None:
    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_NONE, lineterminator="\n")
    try:
        w.writerows([["1", "plain"], ["2", "also"], ["3", "a,b"], ["4", "never"]])
    except csv.Error as e:
        print("stopped:", e)
    w.writerow(["5", "after"])
    print(repr(buf.getvalue()))


def halves(texts: list[str]) -> Iterator[list[int]]:
    for text in texts:
        yield [int(text), int(text) // 2]


def failing_rows() -> None:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    texts = ["8", "6", "x", "2"]
    try:
        w.writerows(halves(texts))
    except ValueError as e:
        print("stopped:", e)
    try:
        w.writerows([text, str(int(text))] for text in texts)
    except ValueError as e:
        print("stopped:", e)
    print(repr(buf.getvalue()))


def views() -> None:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    ages = {"ann": 41, "bob": 7}
    towns = {"ann": "Oslo", "bob": "Rome"}
    w.writerows(ages.items())
    w.writerows(towns.items())
    w.writerows(zip([1, 2], ["a", "b"], strict=True))
    for _ in range(2):
        csv.writer(buf, delimiter="|", lineterminator="\n").writerows([("x", 1), ("y", 2)])
    print(repr(buf.getvalue()))


def main() -> None:
    extra_key()
    refused_text()
    failing_rows()
    views()
    report = Report()
    print(report.write())


if __name__ == "__main__":
    main()
