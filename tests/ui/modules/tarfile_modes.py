import tarfile


def main() -> None:
    with tarfile.open("a.tar.bz2", "r:bz2") as tar:
        print(tar.getnames())
    with tarfile.open("a.tar.gz", "r|gz") as tar:
        print(tar.getnames())
    with tarfile.open("a.tar", "a") as tar:
        tar.add("b.txt")


if __name__ == "__main__":
    main()
