def heavier(a: tuple[str, int], b: tuple[str, int]) -> tuple[str, int]:
    return max(a, b, key=lambda pair: pair[1])


def main() -> None:
    print(max(3, 7, 5, key=lambda n: -n), min(2.5, -4.0, key=abs))
    print(max("aaa", "bb", key=len), min("aaa", "bb", "c", key=len))
    first, second = ("x", 2), ("y", 2)
    print(heavier(first, second), heavier(second, first), first)
    words = ["b", "ccc"]
    print(max(words[0], words[1], "dd", key=len))


if __name__ == "__main__":
    main()
