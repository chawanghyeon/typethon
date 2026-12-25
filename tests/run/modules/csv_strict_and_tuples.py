import csv
import io
import sys
import tempfile
from pathlib import Path
from typing import TextIO

from typethon import inout

FIELDS = ("name", "count")


def strict_rows(text: str) -> None:
    try:
        for row in csv.reader(io.StringIO(text), strict=True):
            print(row)
    except csv.Error as e:
        print(e)


def report(rows: list[dict[str, str]], out: inout[TextIO]) -> None:
    w = csv.DictWriter(out, fieldnames=FIELDS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)


def table(out: inout[TextIO]) -> int:
    w = csv.writer(out, lineterminator="\n")
    written = w.writerow(["id", "note"])
    for i, note in enumerate(["a, b", 'say "hi"']):
        written += w.writerow([i, note])
    csv.writer(out, lineterminator="\n").writerow(list(FIELDS))
    return written


def counted(source: inout[TextIO]) -> int:
    total = 0
    for row in csv.DictReader(source):
        total += int(row["count"])
    return total


def held(path: Path) -> None:
    f = path.open("w", newline="")
    with f:
        w = csv.writer(f)
        w.writerow(("x", 1))
    print(path.read_bytes())


def main() -> None:
    strict_rows('a,"b,c"\nd,"e""f"\n')
    strict_rows('a,b\n"c"d,e\n')
    strict_rows('a,"b\n')
    print(list(csv.reader(['a, b,  "c d"', 'x, "y, z",w'], skipinitialspace=True)))
    print(list(csv.reader(['"c"d,e'])))
    for row in csv.DictReader(["ann;3", "bob;4"], fieldnames=("name", "count"), delimiter=";", strict=True):
        print(row["name"], row["count"])
    for row in csv.DictReader(["ann,3"], FIELDS):
        print(row["count"])
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "out.csv"
        held(path)
        with open(path, "w", newline="") as f:
            report([{"name": "ann", "count": "3"}, {"name": "bob", "count": "4"}], f)
        with open(path, newline="") as f:
            print(counted(f))
        print(path.read_text())
    print(table(sys.stdout))


if __name__ == "__main__":
    main()
