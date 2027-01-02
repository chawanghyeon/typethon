import os


def main() -> None:
    print(os.fork())
    print(os.getcwdb())
    os.putenv("A", "b")
    print(os.path.samestat(os.stat("a"), os.stat("b")))


if __name__ == "__main__":
    main()
