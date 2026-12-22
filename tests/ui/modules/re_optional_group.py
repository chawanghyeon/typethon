import re


def main() -> None:
    m = re.match(r"(a)?b", "b")
    if m is not None:
        print(m.group(1).upper())


if __name__ == "__main__":
    main()
