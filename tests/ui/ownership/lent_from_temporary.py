from typethon import borrow
def first(rows: list[list[int]]) -> borrow[list[int]]:
    return rows[0]


def build() -> list[list[int]]:
    return [[1], [2]]


def main() -> None:
    kept = first(build())
    print(kept)
    print(first(build()))


if __name__ == "__main__":
    main()
