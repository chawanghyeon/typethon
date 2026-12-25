def pick(flag: bool, more: list[str]) -> tuple[str, ...]:
    suffixes = ("",) if flag else tuple(more)
    return suffixes


def total(xs: list[int], ys: dict[int, str]) -> None:
    print(sorted(set(xs) - ys.keys()), bytes("abc", encoding="ascii"), bytes("é", "utf-8"))


def main() -> None:
    print(pick(True, ["a"]), pick(False, ["a"]))
    total([1, 2], {1: "a"})


if __name__ == "__main__":
    main()
