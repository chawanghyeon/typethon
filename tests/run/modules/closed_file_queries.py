import tempfile
from pathlib import Path


def text(p: Path) -> None:
    f = open(p)
    f.close()
    for name in ("read", "tell", "fileno", "readable", "writable", "seekable"):
        try:
            if name == "read":
                print(f.read())
            elif name == "tell":
                print(f.tell())
            elif name == "fileno":
                print(f.fileno())
            elif name == "readable":
                print(f.readable())
            elif name == "writable":
                print("text", name, f.writable())
            else:
                print(f.seekable())
        except ValueError as e:
            print("text", name, e)


def raw(p: Path) -> None:
    f = open(p, "rb")
    f.close()
    for name in ("read", "fileno", "readable", "writable"):
        try:
            if name == "read":
                print(f.read())
            elif name == "fileno":
                print(f.fileno())
            elif name == "readable":
                print(f.readable())
            else:
                print("raw", name, f.writable())
        except ValueError as e:
            print("raw", name, e)


def written(p: Path) -> None:
    f = open(p, "w")
    f.close()
    print("written", "readable", f.readable())
    try:
        print(f.writable())
    except ValueError as e:
        print("written", "writable", e)


def updated(p: Path) -> None:
    f = open(p, "r+")
    f.close()
    for name in ("readable", "writable"):
        try:
            print(f.readable() if name == "readable" else f.writable())
        except ValueError as e:
            print("updated", name, e)


def temporary() -> None:
    f = tempfile.TemporaryFile()
    f.close()
    for name in ("read", "fileno", "readable", "writable", "seekable", "isatty"):
        try:
            if name == "read":
                print(f.read())
            elif name == "fileno":
                print(f.fileno())
            elif name == "readable":
                print(f.readable())
            elif name == "writable":
                print(f.writable())
            elif name == "seekable":
                print(f.seekable())
            else:
                print(f.isatty())
        except ValueError as e:
            print("temporary", name, e)


def temporary_written() -> None:
    f = tempfile.TemporaryFile("wb")
    f.close()
    print("temporary written", "readable", f.readable())
    try:
        print(f.writable())
    except ValueError as e:
        print("temporary written", "writable", e)


def main() -> None:
    with tempfile.TemporaryDirectory() as root:
        p = Path(root) / "a.txt"
        p.write_text("text")
        text(p)
        raw(p)
        written(p)
        updated(p)
    temporary()
    temporary_written()


if __name__ == "__main__":
    main()
