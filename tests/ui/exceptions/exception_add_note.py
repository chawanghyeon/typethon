def parse(s: str) -> int:
    try:
        return int(s)
    except ValueError as err:
        err.add_note("while parsing")
        raise


def main() -> None:
    print(parse("1"))


if __name__ == "__main__":
    main()
