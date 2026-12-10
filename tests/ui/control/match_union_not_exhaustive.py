def describe(v: int | str | None) -> str:
    match v:
        case int(n):
            return f"int {n}"
        case None:
            return "none"


def main() -> None:
    print(describe(1), describe(None))


if __name__ == "__main__":
    main()
