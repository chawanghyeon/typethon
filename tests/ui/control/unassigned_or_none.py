def found_name(names: dict[str, str], wanted: str) -> str | None:
    if wanted:
        found = names.get(wanted)
    return found


def main() -> None:
    print(found_name({"a": "b"}, "a"), found_name({"a": "b"}, "c"))


if __name__ == "__main__":
    main()
