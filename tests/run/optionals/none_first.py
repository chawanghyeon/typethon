import re


def split_line(line: str) -> tuple[str | None, str]:
    kind, rest = None, line
    if ":" in line:
        kind, rest = line.split(":", 1)
    return kind, rest


def last_heading(lines: list[str]) -> str:
    title, count = None, len(lines)
    for line in lines:
        if line.startswith("#"):
            title = line[1:]
    return f"{title} of {count}"


def numbered(text: str) -> str:
    m = re.match(r"(\d+) (.*)", text)
    number, rest = (m.group(1), m.group(2)) if m else (None, text)
    if number is None:
        return f"plain {rest}"
    return f"{number}: {rest}"


def bounds(values: list[int]) -> str:
    low, high = (min(values), max(values)) if values else (None, None)
    return f"{low}..{high}"


def main() -> None:
    print(split_line("a:b:c"), split_line("plain"))
    print(last_heading(["#one", "x", "#two"]), last_heading([]))
    print(numbered("12 apples"), numbered("apples"))
    print(bounds([3, 1, 2]))


if __name__ == "__main__":
    main()
