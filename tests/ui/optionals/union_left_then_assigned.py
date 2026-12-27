def taken(n: int | None) -> str:
    return "nothing" if n is None else f"number {n + 1}"


def look(given: int | str | None) -> str:
    x = given
    if isinstance(x, str):
        return f"text {x}"
    if x is None:
        x = "none"
    return taken(x)


def main() -> None:
    print(look("a"), look(1), look(None))


if __name__ == "__main__":
    main()
