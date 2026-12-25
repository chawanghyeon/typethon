from string import Template


def main() -> None:
    letter = Template("Dear $name, you owe $$${amount} to ${name} and $other_1.")
    print(letter.get_identifiers(), letter.is_valid())
    print(Template("no $ name").is_valid(), Template("$$").get_identifiers(), Template("${open").is_valid())
    print(letter.safe_substitute({"name": "Ann"}))


if __name__ == "__main__":
    main()
