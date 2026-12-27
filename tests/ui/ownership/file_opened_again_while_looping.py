def heads(first: str) -> list[str]:
    out: list[str] = []
    f = open(first)
    for line in f:
        word = line.strip()
        if word.startswith("use "):
            f = open(word[4:])
            out.append(f.readline())
        else:
            out.append(word)
    return out


def nested(first: str) -> int:
    n = 0
    f = open(first)
    for line in f:
        with open(line.strip()) as f:
            n += len(f.read())
    return n


def main() -> None:
    print(heads("a"), nested("b"))


if __name__ == "__main__":
    main()
