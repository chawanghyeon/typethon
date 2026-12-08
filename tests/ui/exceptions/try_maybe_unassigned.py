def f(s: str) -> None:
    try:
        c = s[0]
    except IndexError:
        print("none")
    print(c)


def main() -> None:
    f("")


if __name__ == "__main__":
    main()
