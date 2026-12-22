def main() -> None:
    text = "one\ntwo\r\nthree\rfour\x0bfive\u2028six\n"
    print(text.splitlines())
    print(text.splitlines(True))
    print(text.splitlines(keepends=True))
    print("".splitlines(), "\n".splitlines(), "\n".splitlines(True), "a\r\n".splitlines(True))
    rows = ["a b", "c d\n", "\né"]
    for row in rows:
        print([line.upper() for line in row.splitlines(True)])
    print("hello world".translate(str.maketrans("lo", "01")))
    print("hello world".translate(str.maketrans("lo", "01", "h w")))
    print("héllo wörld".translate(str.maketrans("éö", "eo")))
    print("abc".translate(str.maketrans("aa", "xy")))
    print("abc".translate(str.maketrans("", "", "b")))
    print("".translate(str.maketrans("a", "b")))
    names = ["x-y", "p_q"]
    print([n.translate(str.maketrans("-_", "  ")) for n in names])
    try:
        print("abc".translate(str.maketrans("ab", "x")))
    except ValueError as e:
        print("ValueError:", e)


if __name__ == "__main__":
    main()
