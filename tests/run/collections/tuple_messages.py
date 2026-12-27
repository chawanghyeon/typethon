def place(t: tuple[int, ...], x: int) -> str:
    try:
        return str(t.index(x))
    except ValueError as e:
        return f"ValueError: {e}"


def between(t: tuple[str, ...], x: str, a: int, b: int) -> str:
    try:
        return str(t.index(x, a, b))
    except ValueError as e:
        return f"ValueError: {e}"


def item(t: tuple[int, ...], i: int) -> str:
    try:
        return str(t[i])
    except IndexError as e:
        return f"IndexError: {e}"


def given(*parts: str) -> str:
    try:
        return parts[2]
    except IndexError as e:
        return f"IndexError: {e}"


def listed(rows: list[tuple[int, ...]], i: int, j: int) -> str:
    try:
        return str(rows[i][j])
    except IndexError as e:
        return f"IndexError: {e}"


def main() -> None:
    numbers: tuple[int, ...] = tuple(n * n for n in range(5))
    print(place(numbers, 9), place(numbers, 10), place((), 1))
    words: tuple[str, ...] = ("a", "it's", "b", "a")
    print(between(words, "a", 1, 99), between(words, "a", 1, -1))
    print(between(words, "it's", -2, 9223372036854775807))
    print(item(numbers, -5), item(numbers, 5), item(numbers, -6), given("a", "b"), given("a", "b", "c"))
    rows: list[tuple[int, ...]] = [(1, 2), (3,)]
    print(listed(rows, 0, 1), listed(rows, 1, 1), listed(rows, 2, 0))
    xs = [1, 2]
    try:
        xs[2] = 0
    except IndexError as e:
        print(e)
    try:
        print(list(words).index("c"))
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
