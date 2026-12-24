import io


def first(f: io.TextIO) -> str:
    return f.readline()


def main() -> None:
    print(first(io.StringIO("a\n")))


if __name__ == "__main__":
    main()
