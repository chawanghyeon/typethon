import argparse


def count(text: str) -> int:
    if text == "0":
        raise argparse.ArgumentTypeError(f"{text} is not a count")
    return int(text)


def main() -> None:
    try:
        count("0")
    except argparse.ArgumentTypeError as e:
        print(type(e).__name__, e, repr(e))
    try:
        count("0")
    except Exception as e:
        print(type(e).__name__, e, repr(e))


if __name__ == "__main__":
    main()
