import re


def main() -> None:
    print(re.search(r"(a)\1", "aA", re.I) is not None)


if __name__ == "__main__":
    main()
