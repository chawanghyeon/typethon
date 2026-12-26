import re


def problem(pattern: str) -> str:
    try:
        re.compile(pattern)
    except re.error as e:
        return str(e)
    return ""


def main() -> None:
    print([problem(pattern) for pattern in ("(", "a+", "[b-a]", "(?P<n>x)(?P=n)")])


if __name__ == "__main__":
    main()
