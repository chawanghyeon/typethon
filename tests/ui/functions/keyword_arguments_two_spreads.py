def tags(label: str, **fields: str) -> str:
    return label + str(len(fields))


def main() -> None:
    first: dict[str, str] = {"a": "1"}
    second: dict[str, str] = {"b": "2"}
    print(tags("x", **first, **second))


if __name__ == "__main__":
    main()
