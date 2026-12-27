import tempfile


def written() -> None:
    with tempfile.TemporaryFile("w+") as f:
        f.write("first\nsecond\nthird\n")
        f.seek(0)
        print(repr(f.readline()))
        f.write("LAST\n")
        print(f.tell(), repr(f.read()))
        f.seek(0)
        print(repr(f.read()))
        f.seek(6)
        f.write("SEC")
        f.seek(0)
        print(repr(f.read(8)), f.tell())
        f.seek(f.tell())
        f.write("...")
        f.seek(0)
        print(repr(f.read()), f.write("end"), f.tell())


def cut() -> None:
    with tempfile.NamedTemporaryFile("w+") as f:
        f.write("first\nsecond\nthird\n")
        f.seek(0)
        print(repr(f.read(3)), f.truncate(), repr(f.readline()))
        f.seek(0)
        print(repr(f.read()))
        f.seek(6)
        print(f.truncate(), f.seek(0), repr(f.read()))


def main() -> None:
    written()
    cut()


if __name__ == "__main__":
    main()
