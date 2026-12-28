def doubled(x: int) -> int:
    assert x > 0 and (n := x * 2) > 2, "too small"
    return n


def named(text: str | None) -> str:
    assert not (text is None or (short := text.strip()) == "")
    return short + "."


def both(xs: list[int]) -> int:
    assert len(xs) > 1 and ((a := xs[0]) < (b := xs[1]) and (c := a + b) != 0), f"bad {len(xs)}"
    return a * 100 + b * 10 + c


def parts(text: str, on: bool) -> list[str]:
    assert on and (found := text.split(",")) and len(found) > 1
    found.append("end")
    return found


def plain(text: str | None) -> int:
    assert text is not None, "no " + "text"
    return len(text)


def main() -> None:
    print(doubled(4), named("  ab "), both([1, 2]), parts("a,b", True), plain("abc"))
    try:
        print(doubled(1))
    except AssertionError as e:
        print("small", e)
    try:
        print(both([5]))
    except AssertionError as e:
        print("pair", e)
    for on in (True, False):
        try:
            print(parts("a", on))
        except AssertionError:
            print("parts", on)
    try:
        print(named(None))
    except AssertionError:
        print("named")
    try:
        print(plain(None))
    except AssertionError as e:
        print(e)


if __name__ == "__main__":
    main()
