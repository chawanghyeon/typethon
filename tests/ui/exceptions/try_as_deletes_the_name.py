def f(s: str) -> None:
    e = "before"
    try:
        print(s[0])
    except IndexError as e:
        print("none", e)
    print(e)


def main() -> None:
    f("")


if __name__ == "__main__":
    main()
