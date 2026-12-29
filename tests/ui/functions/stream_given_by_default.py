import sys


def write_all(lines, out=None, err=None):
    out = sys.stdout if out is None else out
    err = err or sys.stderr
    for line in lines:
        print(line, file=out)
    print(len(lines), file=err)


if __name__ == "__main__":
    write_all(["a", "b"])
