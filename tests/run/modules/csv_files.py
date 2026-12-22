import csv
import shutil
import sys
import tempfile


def write_rows(path: str) -> None:
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["name", "note"])
        writer.writerow(["ann", 'says "hi", twice'])
        writer.writerow(["bob", "line\nbreak"])
        writer.writerow(["", ""])
        writer.writerows([["x", "1"], ["y", "2"]])
        writer.writerow(["only"])
        writer.writerow([""])
        writer.writerow([])
        writer.writerow(["lead ", " space", "tab\t"])


def read_rows(path: str) -> None:
    with open(path, newline="") as f:
        print(repr(f.read()))
    with open(path, newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        print(header)
        for row in reader:
            print(row)
    with open(path) as f:
        rows = list(csv.reader(f))
        print(len(rows))


def numbers(path: str) -> None:
    with open(path, "w", newline="") as f:
        out = csv.writer(f)
        out.writerow([1, 2, 3])
        out.writerow([1.5, 2.0, -0.25])
        out.writerow([True, False])
        out.writerow(("tuple", 7, 2.5, True))
        out.writerows([[1, 2], [3, 4]])
    with open(path) as f:
        print(f.read().splitlines())


def options(path: str) -> None:
    with open(path, "w", newline="") as f:
        out = csv.writer(f, delimiter=";", quotechar="'", quoting=csv.QUOTE_ALL, lineterminator="\n")
        out.writerow(["a", "b'c", "d;e"])
        out.writerow(["1", "2", "3"])
    with open(path) as f:
        print(f.read().splitlines())
    with open(path, newline="") as f:
        for row in csv.reader(f, delimiter=";", quotechar="'"):
            print(row)
    with open(path, "w", newline="") as f:
        plain = csv.writer(f, quoting=csv.QUOTE_NONE, lineterminator="\n")
        plain.writerow(["a", "b", ""])
        plain.writerow(["c", "d", "e"])
    with open(path) as f:
        print(f.read().splitlines())
    with open(path, "w", newline="") as f:
        f.write('a, b,  c\nd,"e, f",  g\n\n,,\n')
    with open(path, newline="") as f:
        for row in csv.reader(f, skipinitialspace=True):
            print(row)
    with open(path, newline="") as f:
        for row in csv.reader(f):
            print(row)


def quirks(path: str) -> None:
    with open(path, "w", newline="") as f:
        f.write('"a""b","c\nd",e\r\n"x"y,"z\r\nw"\r\n"unclosed')
    with open(path, newline="") as f:
        for row in csv.reader(f):
            print(row)
    print(list(csv.reader(["p,q", "", "r,s"])))
    print(list(csv.reader(['a,"one', 'two",b', "c\r\n", 'd,"open'])))
    try:
        print(list(csv.reader(["a\nb"])))
    except csv.Error as e:
        print(e)
    print(list(csv.reader(["1,2\n", "3,4\n"])))


def dictionaries(path: str) -> None:
    with open(path, "w", newline="") as f:
        dw = csv.DictWriter(f, fieldnames=["id", "name"])
        dw.writeheader()
        dw.writerow({"id": "1", "name": "ann"})
        dw.writerows([{"id": "2", "name": "bob, jr"}, {"id": "3", "name": ""}])
        try:
            dw.writerow({"id": "9", "zip": "z"})
        except ValueError as e:
            print(e)
        dw.writerow({"id": "4"})
    with open(path, newline="") as f:
        dr = csv.DictReader(f)
        print(dr.fieldnames)
        for row in dr:
            print(row["id"], row["name"], len(row))
    with open(path, "w", newline="") as f:
        loose = csv.DictWriter(f, ["k", "v"], restval="-", extrasaction="ignore", lineterminator="\n")
        loose.writeheader()
        loose.writerow({"k": 1, "extra": 2})
        loose.writerow({"v": 3})
    with open(path) as f:
        print(f.read().splitlines())
    with open(path, "w", newline="") as f:
        f.write("id,name\n4\n5,eve\n\n")
    with open(path, newline="") as f:
        for row in csv.DictReader(f, restval="-"):
            print(row)
    with open(path, "w", newline="") as f:
        f.write("x,y\n1,2\n")
    with open(path, newline="") as f:
        for row in csv.DictReader(f, fieldnames=["a", "b"]):
            print(row)


def standard_output() -> None:
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["a", "b c", "d,e"])
    out.writerow([1, 2])


def main() -> None:
    root = tempfile.mkdtemp()
    path = root + "/data.csv"
    try:
        write_rows(path)
        read_rows(path)
        numbers(path)
        options(path)
        quirks(path)
        dictionaries(path)
        standard_output()
    finally:
        shutil.rmtree(root)
    print(csv.QUOTE_MINIMAL, csv.QUOTE_ALL, csv.QUOTE_NONNUMERIC, csv.QUOTE_NONE)


if __name__ == "__main__":
    main()
