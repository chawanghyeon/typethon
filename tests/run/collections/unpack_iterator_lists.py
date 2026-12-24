from collections.abc import Iterator


def rows(n: int) -> Iterator[list[str]]:
    for i in range(n):
        yield [f"a{i}", f"b{i}"] if i < 3 else ["x"]


def main() -> None:
    for a, b in rows(3):
        if a == "a1":
            break
        print(a, b)
    try:
        for a, b in rows(5):
            if a == "a1":
                continue
            print(a, b)
    except ValueError as e:
        print("bad", e)


if __name__ == "__main__":
    main()
