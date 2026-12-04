def find(xs: list[int], k: int) -> int | None:
    for i, x in enumerate(xs):
        if x == k:
            return i
    return None


def main() -> None:
    at = find([4, 5], 5)
    assert at is not None
    print(at + 1)
    assert len([1]) == 1, "one item"
    print("done")


if __name__ == "__main__":
    main()
