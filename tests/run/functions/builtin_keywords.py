def main() -> None:
    print(round(number=2.567, ndigits=1), round(2.5, ndigits=0))
    print(sum([1, 2], start=3))
    print(pow(2, 3, mod=5), pow(base=2, exp=3))
    print(str(b"ab", encoding="utf-8"), str(b"ab", "ascii"), bytes("x", encoding="utf-8"))
    print(int("101", base=2))
    print("a,b".split(sep=","), "a b c".split(maxsplit=1), b"x")
    print("abab".replace("a", "c", 1), "a\nb".splitlines(keepends=True))
    print(b"a,b".decode(encoding="ascii", errors="strict"))
    print(list(enumerate(iterable=["a"], start=1)))


if __name__ == "__main__":
    main()
