import csv
import io

TEXT = "a\r\nb\rc\n\r\r\n\u00e9d\n\ne\r"


def lines(newline: str) -> None:
    f = io.StringIO(TEXT, newline=newline)
    print(ascii(f.readline()), ascii(f.readline(1)), ascii(f.readlines()))
    f.seek(0)
    print([ascii(line) for line in f])
    f.seek(0)
    print(ascii(f.read()), ascii(f.getvalue()))


def written() -> None:
    f = io.StringIO(newline="")
    f.write("x\r")
    f.write("\ny\rz")
    f.seek(0)
    print(ascii(f.readline(2)), ascii(f.readline()), ascii(f.readline()), ascii(f.readline()), ascii(f.readline()))


def table() -> None:
    f = io.StringIO('name,note\r\n"a","two\r\nlines"\r\nb,\r\n', newline="")
    for row in csv.reader(f):
        print(row)


def main() -> None:
    lines("")
    lines("\n")
    written()
    table()


if __name__ == "__main__":
    main()
