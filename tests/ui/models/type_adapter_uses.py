from pydantic import TypeAdapter

numbers = TypeAdapter(list[int])


def local() -> None:
    inner = TypeAdapter(int)
    print(inner.validate_python(1))


def schema() -> None:
    print(numbers.json_schema())
    print(numbers.validate_json("[1]", strict=True))
    print(numbers)


def main() -> None:
    schema()
    local()


if __name__ == "__main__":
    main()
