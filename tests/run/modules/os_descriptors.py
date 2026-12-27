import os
import tempfile


def born(path: str) -> str:
    try:
        return "born" if os.stat(path).st_birthtime > 0 else "no time"
    except AttributeError:
        return "no field"


def through_pipe(data: bytes) -> bytes:
    source, target = os.pipe()
    copy = os.dup(target)
    os.close(target)
    os.write(copy, data)
    os.close(copy)
    found = os.read(source, 2**31)
    os.close(source)
    return found


def redirected(path: str) -> str:
    first = os.open(path + ".a", os.O_WRONLY | os.O_CREAT)
    second = os.open(path + ".b", os.O_WRONLY | os.O_CREAT)
    print(os.dup2(second, first) == first)
    os.write(first, b"to the second file")
    os.close(first)
    os.close(second)
    with open(path + ".a") as a, open(path + ".b") as b:
        return f"{a.read()!r} {b.read()!r}"


def main() -> None:
    print(through_pipe(b"hello"))
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "out")
        print(redirected(path))
        print(born(path + ".a") in ("born", "no field"))
    try:
        os.dup(-1)
    except OSError as e:
        print(e)


if __name__ == "__main__":
    main()
