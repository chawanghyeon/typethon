from decimal import Decimal


def rounded(text: str) -> None:
    try:
        print(text, round(Decimal(text)))
    except OverflowError as e:
        print(text, "OverflowError", e)
    except ValueError as e:
        print(text, "ValueError", e)


def main() -> None:
    for text in ["2.5", "-0.5", "Infinity", "-Infinity", "NaN", "-NaN12"]:
        rounded(text)


if __name__ == "__main__":
    main()
