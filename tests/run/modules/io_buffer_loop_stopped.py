import io

from typethon import inout


def headers(buf: inout[io.StringIO]) -> list[str]:
    found: list[str] = []
    for line in buf:
        if line == "\n":
            break
        found.append(line.rstrip())
    return found


def main() -> None:
    buf = io.StringIO("one\ntwo\n\nbody a\nbody b\n")
    print(headers(buf), buf.tell(), repr(buf.readline()), repr(buf.read()))
    print(headers(buf), buf.tell())
    raw = io.BytesIO(b"k: 1\nk: 2\nend\nrest")
    for n, item in enumerate(raw):
        if n == 1:
            break
        print(item)
    print(raw.tell(), raw.readline(), raw.read())
    raw.seek(5)
    print(list(raw), raw.readline(2))


if __name__ == "__main__":
    main()
