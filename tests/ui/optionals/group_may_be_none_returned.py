import re


def code_of(text: str) -> str:
    m = re.match(r"a(\d+)?", text)
    return m.group(1) if m else ""


def main() -> None:
    print(code_of("a12"))


if __name__ == "__main__":
    main()
