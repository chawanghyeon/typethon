def label(template: str, value: int | list[str]) -> str:
    return template.format(value)


def main() -> None:
    print(label("{}", 3))


if __name__ == "__main__":
    main()
