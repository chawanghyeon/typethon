def f(s: str) -> None:
    try:
        print(s[0])
    except UnicodeTranslateError:
        print("none")


def main() -> None:
    f("")


if __name__ == "__main__":
    main()
