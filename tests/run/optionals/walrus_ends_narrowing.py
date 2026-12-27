from typethon import inout


def halved(n: int) -> int | None:
    return n // 2 if n % 2 == 0 else None


def either(n: int) -> int | str | None:
    if n > 5:
        return n
    if n > 0:
        return "few"
    return None


def noted(x: int | None, seen: inout[list[str]]) -> bool:
    seen.append("none" if x is None else f"int {x}")
    return True


def skipped(n: int, given: int) -> str:
    x: int | None = halved(14)
    assert x is not None
    if n > 0 and (x := halved(given)) == 3:
        return "three"
    return f"kept {x}"


def after_none_test(x: int | None) -> str:
    if x is not None and (x := halved(x)) != 4:
        return f"went on with {x}"
    return f"ended with {x}"


def after_or(x: int | None) -> str:
    if x is None or (x := halved(x)) == 4:
        return f"early {x}"
    shown = [x]
    return f"late {x} {shown}"


def tested_again(n: int) -> str:
    x: int | None = halved(2)
    assert x is not None
    if (x := halved(n)) is None:
        return f"missing {x}"
    return f"found {x + 1}"


def tested_once_more(x: int | None) -> int:
    if x is not None and (x := halved(x)) is not None:
        return x + 1
    return -1


def left_member(x: int | str | None, n: int) -> str:
    if not isinstance(x, str) and (x := either(n)) is not None:
        return f"now {x}"
    return f"still {x}"


def shown(x: int | None) -> str:
    return "none" if x is None else f"int {x}"


def in_a_branch(n: int, on: bool) -> str:
    x: int | None = halved(6)
    assert x is not None
    print(shown(x := halved(n)) if on else "off")
    return f"after {x}"


def in_a_loop(limit: int) -> list[str]:
    seen: list[str] = []
    x: int | None = 5
    n = 1
    while noted(x, seen) and (x := halved(n)) != limit:
        n += 1
    seen.append(f"last {x}")
    return seen


def main() -> None:
    print(skipped(0, 1), skipped(1, 6), skipped(1, 8), skipped(1, 1))
    print(after_none_test(None), after_none_test(8), after_none_test(6), after_none_test(5))
    print(after_or(None), after_or(8), after_or(6), after_or(5))
    print(tested_again(3), tested_again(4))
    print(tested_once_more(None), tested_once_more(8), tested_once_more(5))
    print(left_member("a", 9), left_member(1, 9), left_member(1, 2), left_member(None, 0))
    print(in_a_branch(3, True), in_a_branch(3, False), in_a_branch(4, True))
    print(in_a_loop(2))


if __name__ == "__main__":
    main()
