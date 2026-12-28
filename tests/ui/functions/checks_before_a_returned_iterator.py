from collections.abc import Iterator


def fields(line: str, wanted: int) -> Iterator[str]:
    parts = line.split(",")
    if len(parts) != wanted:
        raise ValueError(f"{len(parts)} fields, not {wanted}")
    return iter(parts)


def noted(line: str) -> list[str]:
    print("reads", line)
    return line.split()


def words(line: str) -> Iterator[str]:
    return iter(noted(line))


def longest(lines: list[str]) -> Iterator[str]:
    found: list[str] = []
    for line in lines:
        found.append(line.strip())
    return iter(sorted(found))


def main() -> None:
    print(list(fields("a,b", 2)), list(words("c d")), list(longest([" f ", "e"])))


if __name__ == "__main__":
    main()
