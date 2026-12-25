def label(name: str) -> str:
    return str.__str__(name).upper()


def main() -> None:
    print(label("a"))


if __name__ == "__main__":
    main()
