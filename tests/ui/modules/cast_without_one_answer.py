from typing import Any, cast


def first(rows: Any) -> str:
    return cast(str, rows[0])


def size(rows: Any) -> int:
    return len(cast(list[Any], rows))


def main() -> None:
    print(first(["a"]), size([1, 2]))


if __name__ == "__main__":
    main()
