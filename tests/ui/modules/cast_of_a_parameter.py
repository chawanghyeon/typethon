from typing import Any, cast


def size(rows: Any) -> int:
    rows = cast(list[Any], rows)
    return len(rows)


def main() -> None:
    print(size([1, 2]))


if __name__ == "__main__":
    main()
