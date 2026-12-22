import sys

PATH = "/tmp/typethon_files_text.txt"
MISSING = "/tmp/typethon_no_such_dir/none.txt"


def write_lines(path: str, words: list[str]) -> int:
    count = 0
    with open(path, "w", encoding="utf-8") as f:
        for w in words:
            count += f.write(w + "\n")
        print("tail", file=f)
        print("a", "b", 3, sep="-", end="!\n", file=f)
        f.writelines([w + ";" for w in words])
        f.write("\n")
    return count


def append_line(path: str, text: str) -> None:
    with open(path, "a") as f:
        f.write(text)


def read_all(path: str) -> None:
    with open(path) as f:
        text = f.read()
    print(len(text), text.count("\n"))
    with open(path, "r") as f:  # noqa: UP015
        first = f.readline()
        rest = f.readlines()
    print(repr(first), len(rest))
    with open(path, "rt", encoding="utf-8") as f:  # noqa: UP015
        for line in f:
            print(len(line), line.rstrip("\n"))


def newlines(path: str) -> None:
    with open(path, "w") as f:
        f.write("a\r\nb\rc\n")
    with open(path) as f:
        print(repr(f.read()))
    with open(path) as f:
        print(f.readlines())


def errors(path: str) -> None:
    try:
        with open(MISSING) as f:
            print(f.read())
    except FileNotFoundError as e:
        print("not found", e)
    try:
        with open(MISSING, "w") as f:
            f.write("x")
    except OSError as e:
        print("os", e)
    try:
        with open("/tmp") as f:
            print(f.read())
    except IsADirectoryError as e:
        print("directory", e)
    try:
        with open(path, "x") as f:
            f.write("x")
    except FileExistsError as e:
        print("exists", e)
    f = open(path)
    f.close()
    try:
        f.read()
    except ValueError as e:
        print("closed", e)


def reopened(path: str) -> int:
    total = 0
    for i in range(3):
        with open(path, "w") as f:
            f.write("x" * (i + 1))
        with open(path) as f:
            total += len(f.read())
    return total


def main() -> None:
    print(write_lines(PATH, ["one", "two", "héllo wörld ✓"]))
    append_line(PATH, "appended\n")
    read_all(PATH)
    newlines(PATH)
    errors(PATH)
    print(reopened(PATH))
    sys.stdout.write("direct\n")
    print("printed")
    sys.stdout.write("direct again\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
