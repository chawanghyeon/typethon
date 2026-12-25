MISSING = object()


def main() -> None:
    values = {"a": 1}
    print(values.get("b") is None)


if __name__ == "__main__":
    main()
