import re


def main() -> None:
    print(re.sub(r"(a)", r"\2", "a"))
    print(re.sub(r"(?P<x>a)", r"\g<y>", "a"))


if __name__ == "__main__":
    main()
