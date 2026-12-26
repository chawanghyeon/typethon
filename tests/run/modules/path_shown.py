import os

NAMES = ("no\x85name", "no\u200bname", "no\u2028name", "no\xa0name", "no\U000e0001name")


def opened(name: str) -> str:
    try:
        with open(name) as f:
            return f.read()
    except FileNotFoundError as e:
        return str(e)


def asked(name: str) -> str:
    try:
        return os.environ[name]
    except KeyError as e:
        return str(e)


def main() -> None:
    for name in NAMES:
        print(ascii(opened(name)))
        print(ascii(asked(name)))


if __name__ == "__main__":
    main()
