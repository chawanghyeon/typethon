def describe(xs: list[int], name: str, d: dict[str, int]) -> str:
    if not xs:
        return "no items"
    if name and d:
        return name + " " + str(len(xs))
    return "anonymous" if not name else "empty dict"


def main() -> None:
    stack = [1, 2, 3]
    while stack:
        print(stack.pop())
    print(describe([], "a", {}), describe([1], "kim", {"a": 1}), describe([1], "", {}), describe([1], "x", {}))
    num = ""
    for ch in "12a34":
        if ch == "a" and num:
            print(num)
            num = ""
        else:
            num += ch
    empty = not num
    print(empty, "yes" if num else "no", not [0])


if __name__ == "__main__":
    main()
