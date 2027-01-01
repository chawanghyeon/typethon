import copy


class Sink:
    def __init__(self, path: str) -> None:
        self.rows: list[int] = [1]
        self.path: str = path

    def __enter__(self) -> "Sink":
        return self

    def __exit__(self, *exc: object) -> None:
        print("end", self.path)


def main() -> None:
    with open("target/xtask/looped_x.txt", "w") as f:
        f.write("use target/xtask/looped_y.txt\nb\nc\n")
    with open("target/xtask/looped_y.txt", "w") as f:
        f.write("other\nz\n")
    rows = copy.deepcopy([[1]])
    print(rows)
    f = open("target/xtask/looped_x.txt")
    for line in f:
        word = line.strip()
        if word.startswith("use "):
            g = open(word[4:])
            print(g.readline())
        else:
            print(word)
    f = open("target/xtask/looped_x.txt")
    n = 0
    for line in f:
        with open("target/xtask/looped_y.txt") as g:
            n += len(g.read())
    print(n, f.closed)
    with open("target/xtask/looped_x.txt") as a, open("target/xtask/looped_y.txt") as b, Sink("s") as s:
        for left, right in zip(a, b):
            print(left.strip(), right.strip(), s.path)
        for at, rest in enumerate(a):
            print(at, rest, a.closed)
    files = [open("target/xtask/looped_x.txt"), open("target/xtask/looped_y.txt")]
    for one in files:
        print(one.readline(), one.tell())
        one.close()
    held = {"target/xtask/looped_x.txt": open("target/xtask/looped_x.txt")}
    print(held["target/xtask/looped_x.txt"].readlines())
    with open("target/xtask/looped_x.txt") as f:
        print(max(f, key=len), end="")
        f.seek(0)
        print(sorted(f))
        f.seek(0)
        first, *more = f
        print(first, more, dict(enumerate(open("target/xtask/looped_y.txt"))), {line: 1 for line in open("target/xtask/looped_y.txt")})
    try:
        with open("target/xtask/looped_x.txt") as f:
            print(f.read(2))
            raise KeyError("target/xtask/looped_x.txt")
    except KeyError:
        print(f.closed)


if __name__ == "__main__":
    main()
