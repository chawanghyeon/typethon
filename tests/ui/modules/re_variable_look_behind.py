import re


def main() -> None:
    print(re.search(r"(?<=a+)b", "aab") is not None)


if __name__ == "__main__":
    main()
