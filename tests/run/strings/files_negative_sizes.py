import os

PATH = "negative_sizes.bin"


def binary() -> None:
    with open(PATH, "rb") as f:
        for size in (-2, -100):
            try:
                print(f.read(size))
            except ValueError as e:
                print("refused", e, f.tell())
        print(f.read(3), f.readline(-2), f.read(-1), f.read(0))
    with open(PATH, "r+b") as g:
        try:
            print(g.read(-2))
        except ValueError as e:
            print("refused", e)


def main() -> None:
    with open(PATH, "wb") as out:
        out.write(b"one\ntwo\n")
    binary()
    with open(PATH) as t:
        print(repr(t.read(-2)))
    os.remove(PATH)


if __name__ == "__main__":
    main()
