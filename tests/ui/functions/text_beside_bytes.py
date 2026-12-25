def titled(line):
    head = line.strip()
    return "title " + head


def read(raw):
    return raw.decode("utf-8")


def main() -> None:
    data = b"abc"
    print(len(data))


if __name__ == "__main__":
    main()
