import io
import sys


class Keep:
    def __init__(self, stream):
        self.stream = stream

    def put(self, s):
        self.stream.write(s)


def show(rows, out):
    for r in rows:
        out.write(r)


def lines(f):
    return [line.strip() for line in f]


def main():
    b = io.StringIO()
    show(["b"], b)
    Keep(sys.stdout).put("k")
    show(["a"], sys.stdout)
    with open("/etc/hosts") as f:
        print(len(lines(f)) > 0)


if __name__ == "__main__":
    main()
