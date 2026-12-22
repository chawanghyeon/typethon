def tags(label: str, **fields: str) -> str:
    return label + str(len(fields))


def main() -> None:
    print(tags("a", size=3))


if __name__ == "__main__":
    main()
