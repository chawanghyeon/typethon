import re


def has(pattern: str, text: str) -> bool:
    return re.search(pattern, text) is not None


def main() -> None:
    print(has("a+", "caat"))


if __name__ == "__main__":
    main()
