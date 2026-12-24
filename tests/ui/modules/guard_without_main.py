import sys


def double(n: int) -> int:
    return n * 2


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(double(int(sys.argv[1])))
    else:
        print(double(4))
