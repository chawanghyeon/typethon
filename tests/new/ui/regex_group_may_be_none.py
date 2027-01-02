import re


def first(m: re.Match[str]) -> str:
    return m.group(1)


def main() -> None:
    m = re.match(r"(\d+)-(\w+)(!)?", "12-ab")
    if m is not None:
        print(int(m.group(1)), m.group(2).upper(), len(m.group(1)))
        name: str = m.group(2)
        if m[1] is not None and m[3] is None:
            print(name, first(m))
    print(re.findall(r"a", b"a"))


if __name__ == "__main__":
    main()
