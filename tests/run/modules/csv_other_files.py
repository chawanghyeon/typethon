import codecs
import csv
import os
import tempfile
from tempfile import TemporaryFile


def temporary() -> None:
    with tempfile.NamedTemporaryFile("w+", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["name", "note"])
        w.writerow(["a", 'two\r\nlines, "quoted"'])
        f.seek(0)
        for row in csv.reader(f):
            print(row)
        f.seek(0)
        for entry in csv.DictReader(f):
            print(entry)


def unnamed() -> None:
    f = TemporaryFile("w+", newline="")
    f.write("a;b\r\n1;2\r\n")
    f.seek(0)
    print(list(csv.reader(f, delimiter=";")))
    f.close()


def coded(folder: str) -> None:
    path = os.path.join(folder, "coded.csv")
    with codecs.open(path, "w", "latin-1") as out:
        out.write('name,city\r\nZo\xeb,"K\xf6ln, Rhein"\r\n')
    with codecs.open(path, "r", "latin-1") as f:
        for row in csv.reader(f):
            print(row)


def main() -> None:
    temporary()
    unnamed()
    with tempfile.TemporaryDirectory() as folder:
        coded(folder)


if __name__ == "__main__":
    main()
