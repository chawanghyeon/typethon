def parse(s: str) -> int:
    try:
        return int(s)
    except ValueError as err:
        try:
            raise KeyError(s) from err
        except KeyError as e:
            print(e.__cause__)
        return 0


def main() -> None:
    print(parse("x"))


if __name__ == "__main__":
    main()
