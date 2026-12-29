def pairs(a: list[str], b: list[str]):
    rows = []
    for i in range(max(len(a), len(b))):
        rows.append((i if i < len(a) else None, i if i < len(b) else None))
    return rows


def cell(lines: list[str], number, width: int) -> str:
    if number is None:
        return " " * width
    return lines[number].ljust(width)


def main() -> None:
    old, new = ["a", "b"], ["c"]
    for i, j in pairs(old, new):
        print(cell(old, i, 3) + "|" + cell(new, j, 3) + "|")


if __name__ == "__main__":
    main()
