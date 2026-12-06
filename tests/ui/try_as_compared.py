def f(s: str) -> None:
    try:
        print(s[0])
    except IndexError as e:
        print(e == e)


def main() -> None:
    f("")


if __name__ == "__main__":
    main()
