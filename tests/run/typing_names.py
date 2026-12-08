from typing import Final, Optional, Union

LIMIT: Final = 3
SCALE: Final[float] = 2.5


def find(xs: list[int], target: int) -> Optional[int]:  # noqa: UP045
    for i, x in enumerate(xs):
        if x == target:
            return i
    return None


def first_long(words: list[str], size: Union[int, None] = None) -> Union[str, None]:  # noqa: UP007
    for w in words:
        if size is None or len(w) > size:
            return w
    return None


def main() -> None:
    xs = [4, 7, 9]
    print(find(xs, 7), find(xs, 1))
    print(first_long(["a", "abcd"], LIMIT), first_long([]), first_long(["z"]))
    found: Optional[str] = first_long(["ab", "abcdef"], LIMIT)  # noqa: UP045
    if found is not None:
        print(found.upper(), LIMIT * SCALE)


if __name__ == "__main__":
    main()
