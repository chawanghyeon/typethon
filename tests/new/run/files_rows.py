from collections.abc import Iterator
from dataclasses import dataclass


def lines(path: str) -> Iterator[str]:
    with open(path) as f:
        for line in f:
            yield line.rstrip()


def raw(path: str) -> Iterator[bytes]:
    with open(path, "rb") as f:
        yield from f


@dataclass
class Row:
    name: str
    size: int


def rows(path: str) -> list[Row]:
    out: list[Row] = []
    with open(path, encoding="utf-8") as f:
        header = f.readline().strip().split(",")
        for number, line in enumerate(f, start=2):
            name, size = line.strip().split(",")
            try:
                out.append(Row(name, int(size)))
            except ValueError as e:
                print(f"{path}:{number}: {e}", header)
    return out


def copy_file(source: str, into: str) -> int:
    count = 0
    with open(source, "rb") as a, open(into, "wb") as b:
        while True:
            part = a.read(3)
            if not part:
                break
            count += b.write(part)
    return count


LOG = open("target/xtask/rows_log.txt", "w")


def log(text: str) -> None:
    global LOG
    print(text, file=LOG)
    LOG.flush()


def main() -> None:
    with open("target/xtask/t.csv", "w", encoding="utf-8") as f:
        f.writelines(f"{a},{b}\n" for a, b in [("name", "size"), ("é", "2"), ("b", "x"), ("c", "3")])
    print(rows("target/xtask/t.csv"), list(lines("target/xtask/t.csv")), b"".join(raw("target/xtask/t.csv")))
    print(copy_file("target/xtask/t.csv", "target/xtask/u.csv"))
    first = next(lines("target/xtask/u.csv"))
    print(first)
    log("one")
    log("two")
    print(open("target/xtask/rows_log.txt").read())
    try:
        rows("absent.csv")
    except FileNotFoundError as e:
        print(f"cannot read {e.filename}: {e.strerror}", type(e).__name__)
    with open("target/xtask/u.csv", "wb") as b:
        b.writelines([b"a", b"b"])
        b.write(bytearray(b"c"))
    with open("target/xtask/u.csv", encoding="latin-1") as f, open("target/xtask/v.txt", "w", encoding="ascii", errors="replace", newline="\r\n") as g:
        g.write(f.read() + "é\n")
    print(open("target/xtask/v.txt", "rb").read())
    try:
        with open("target/xtask/v.txt", "w", encoding="ascii") as g:
            g.write("é")
    except UnicodeEncodeError as e:
        print(e)
    with open("target/xtask/v.txt", "wb") as b:
        b.write(b"ok\n" * 3000 + b"\xff\xfe")
    try:
        with open("target/xtask/v.txt") as f:
            for line in f:
                pass
    except UnicodeDecodeError as e:
        print(e, e.start)


if __name__ == "__main__":
    main()
