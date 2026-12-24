from collections.abc import Iterator


def made(n: int) -> list[str]:
    print("made", n)
    return [f"{n}{c}" for c in "abc"]


def steps(n: int) -> Iterator[int]:
    try:
        for i in range(n):  # noqa: UP028
            yield i
    finally:
        print("closed", n)


def found(rows: list[list[str]]) -> int:
    seen = 0
    for row in rows:
        for item in [text + "." for text in row]:
            if item == "b.":
                break
            seen += 1
        else:
            continue
        seen += 100
    return seen


def main() -> None:
    rows = [[1, 2], [], [3, 4]]
    print(any(x > 3 for row in rows for x in row), all(x > 0 for row in rows for x in row))
    print(any(x > 9 for row in rows for x in row), all(x < 3 for row in rows for x in row))
    print(any(x == y for x in range(3) if x for y in range(5) if y > 3))
    print(any(x == y for x in range(3) for y in range(3)))
    print(any(text == "1b" for n in range(3) for text in made(n)))
    print(all(text != "0c" for n in range(3) if n != 1 for text in made(n) if "c" in text))
    print(any(i == 1 for n in [1, 2, 3] for i in steps(n)))
    print(any(a + b + c == 5 for a in range(3) for b in range(3) for c in range(2)))
    print(sum(x * y for x in range(3) for y in range(3)), max(x - y for x in range(3) for y in range(1, 3)))
    print("".join(a + b for a in "xy" for b in "12"), sorted(-x for row in rows for x in row))
    print(found([["a", "b", "c"], ["d"], ["b"]]))


if __name__ == "__main__":
    main()
