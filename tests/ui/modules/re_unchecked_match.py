import re

SIZE = re.compile(r"(\d+)(?:px|(em))")


def main() -> None:
    m = SIZE.match("12px")
    print(m.group(1))
    if m is not None:
        print(m.group(1).upper(), m.group(2).upper(), m["2"])


if __name__ == "__main__":
    main()
