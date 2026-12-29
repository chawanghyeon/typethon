def cell(lines: list[str], number: int | None, kind: str) -> str:
    if kind == "-":
        return lines[number]
    text = "[" + lines[number] + "]"
    return text


def main() -> None:
    print(cell(["a", "b"], 1, "-"), cell(["a", "b"], 0, "+"))


if __name__ == "__main__":
    main()
