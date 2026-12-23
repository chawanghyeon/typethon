import csv
import io
from io import BytesIO, StringIO

from typethon import inout


def writing() -> None:
    buf = StringIO()
    print(buf.write("alpha\nbeta\n"))
    print("gamma", file=buf)
    print("x", "y", sep="+", end="!\n", file=buf)
    buf.writelines(["one\n", "two\n"])
    print(repr(buf.getvalue()), buf.tell())
    print(buf.read(), repr(buf.read(3)))
    buf.seek(0)
    print(repr(buf.readline()), repr(buf.readline(3)), buf.tell())
    print(buf.readlines())
    print(repr(buf.readline()))
    buf.seek(0)
    for line in buf:
        print(line.rstrip())
    print(buf.closed)


def overwriting() -> None:
    buf = StringIO("abcdef")
    print(buf.tell(), buf.read(2), buf.tell())
    buf.write("XY")
    print(buf.getvalue())
    buf.seek(10)
    buf.write("!")
    print(repr(buf.getvalue()), len(buf.getvalue()))
    print(buf.truncate(3), repr(buf.getvalue()), buf.tell())
    print(buf.seek(0, 2), buf.seek(0, 1))
    buf.seek(0)
    print(buf.truncate(), repr(buf.getvalue()))


def unicode_text() -> None:
    buf = io.StringIO("héllo\nwörld\n")
    print(repr(buf.read(2)), buf.tell())
    print(repr(buf.readline()), buf.tell())
    buf.write("Ü")
    print(repr(buf.getvalue()))


def errors() -> None:
    buf = io.StringIO("text")
    try:
        buf.seek(-1)
    except ValueError as e:
        print(e)
    try:
        buf.seek(1, 1)
    except OSError as e:
        print(e)
    try:
        buf.seek(1, 2)
    except OSError as e:
        print(e)
    try:
        buf.seek(0, 3)
    except ValueError as e:
        print(e)
    try:
        buf.truncate(-1)
    except ValueError as e:
        print(e)
    buf.close()
    print(buf.closed)
    try:
        buf.write("x")
    except ValueError as e:
        print(e)
    try:
        buf.getvalue()
    except ValueError as e:
        print(e)


def with_block() -> None:
    with StringIO("line one\nline two\n") as buf:
        first = buf.readline()
        print(repr(first))
        print(repr(buf.read()))
    print(buf.closed)


def fill(out: inout[io.StringIO], n: int) -> None:
    for i in range(n):
        out.write(f"{i}:")
        print(i * i, file=out)


def passing() -> None:
    buf = io.StringIO()
    fill(buf, 3)
    print(repr(buf.getvalue()))


def tables() -> None:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["name", "note"])
    w.writerow(["ann", "says, hi"])
    w.writerows([["b", "1"], ["c", "2"]])
    print(repr(out.getvalue()))
    source = io.StringIO(out.getvalue())
    for row in csv.reader(source):
        print(row)
    dicts = StringIO("k,v\r\na,1\r\nb,2\r\n")
    for record in csv.DictReader(dicts):
        print(record)
    named = io.StringIO()
    d = csv.DictWriter(named, fieldnames=["x", "y"])
    d.writeheader()
    d.writerow({"x": "1", "y": "2"})
    print(repr(named.getvalue()))


def raw() -> None:
    b = BytesIO(b"ab\ncd\n")
    print(b.read(2), b.tell(), b.readline(), b.readlines())
    b.seek(0)
    print(b.write(b"XY"), b.getvalue())
    b.seek(-2, 2)
    print(b.read(), b.seek(1), b.seek(-5, 1), b.tell())
    b.seek(8)
    b.write(b"!")
    print(b.getvalue(), len(b.getvalue()))
    print(b.truncate(2), b.getvalue())
    source = BytesIO(b"p\nq\n")
    for line in source:
        print(line)
    with BytesIO() as w:
        w.write(b"one")
        w.write(b"two")
        print(w.getvalue())
    try:
        w.read()
    except ValueError as e:
        print(e)
    try:
        b.seek(-1)
    except ValueError as e:
        print(e)


def many() -> None:
    buf = io.StringIO()
    for i in range(2000):
        buf.write(str(i))
    text = buf.getvalue()
    print(len(text), text[:12], text[-6:])


def main() -> None:
    writing()
    overwriting()
    unicode_text()
    errors()
    with_block()
    passing()
    tables()
    raw()
    many()


if __name__ == "__main__":
    main()
