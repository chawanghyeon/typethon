PATH = "target/xtask/errors.txt"


def store(data: bytes) -> None:
    with open(PATH, "wb") as f:
        f.write(data)


def opened() -> None:
    store(b"a\xffb\r\nc\xe4\xb8\n\xc3\xa9")
    with open(PATH, errors="replace") as f:
        print(repr(f.read()))
    with open(PATH, encoding="utf-8", errors="ignore") as f:
        for line in f:
            print(repr(line))
    with open(PATH, "r", errors="replace", newline="") as f:  # noqa: UP015
        print(f.readlines())
    try:
        with open(PATH, errors="strict") as f:
            print(f.read())
    except UnicodeDecodeError as e:
        print(e)
    try:
        with open(PATH, errors=None) as f:
            print(f.readline())
    except UnicodeDecodeError:
        print("strict by default")


def nothing_left() -> None:
    store(b"\xff\xfe")
    with open(PATH, errors="ignore") as f:
        print(repr(f.readline()), f.readlines(), repr(f.read()))


def written() -> None:
    with open(PATH, "w", encoding="utf-8", errors="replace", newline="\n") as f:
        f.write("é\n")
    with open(PATH, "a", errors="strict") as f:
        f.write("end")
    with open(PATH, "rb") as g:
        print(g.read())


def main() -> None:
    opened()
    nothing_left()
    written()


if __name__ == "__main__":
    main()
