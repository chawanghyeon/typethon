def last_line(lines: list[str]) -> int:
    line: str
    total = 0
    for line in lines:
        total += len(line)
    return total


def split_pair(text: str) -> str:
    key: str
    value: str
    key, value = text.split("=")
    return f"{value} <- {key}"


def main() -> None:
    print(last_line(["ab", "cde"]))
    print(split_pair("a=1"))


if __name__ == "__main__":
    main()
