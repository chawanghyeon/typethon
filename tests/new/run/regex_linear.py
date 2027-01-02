import re


def main() -> None:
    hard = "a" * 20000
    print(re.match(r"(?:a|a)*$", hard + "b") is None, re.match(r"(a*)*b", hard) is None)
    print(re.match(r"(x+x+)+y", "x" * 2000) is None, re.search(r"^(\w+\s?)*$", "a" * 2000 + "!") is None)


if __name__ == "__main__":
    main()
