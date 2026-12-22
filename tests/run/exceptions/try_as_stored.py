def f(s: str) -> None:
    try:
        print(s[0])
    except IndexError as e:
        kept = e
        print(kept)


def main() -> None:
    f("")


if __name__ == "__main__":
    main()
