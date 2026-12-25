def check(n: int | None, s: str) -> bool:
    if n is not None and (type(n) is not int or n < 1):
        return False
    return type(s) is str


def main() -> None:
    print(check(1, "a"), check(None, "b"))


if __name__ == "__main__":
    main()
