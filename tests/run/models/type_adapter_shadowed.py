from pydantic import TypeAdapter

numbers = TypeAdapter(list[int])


class Reader:
    def validate_json(self, text: str) -> str:
        return f"read {text}"


def total(numbers: list[int]) -> int:
    return sum(numbers) + len(numbers)


def largest(text: str) -> int:
    return max(numbers.validate_json(text))


def other(numbers: Reader) -> str:
    return numbers.validate_json("[1]")


def local() -> int:
    numbers = [7, 8]
    numbers.append(9)
    return len(numbers)


def main() -> None:
    print(total([1, 2, 3]))
    print(largest("[4, 9, 2]"))
    print(total(numbers.validate_json("[5, 6]")))
    print([numbers * 2 for numbers in range(3)])
    print(other(Reader()), local())


if __name__ == "__main__":
    main()
