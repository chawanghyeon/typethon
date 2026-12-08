def main() -> None:
    text = "  a b  c  "
    print(text.split(None, 1), text.split(maxsplit=0), text.split(None, -1), "".split(None, 0))
    print(text.rsplit(), text.rsplit(None, 1), text.rsplit(maxsplit=2), "x".rsplit(None, 0))
    row = "k=v=w"
    print(row.split("=", 1), row.split("=", maxsplit=0), row.split(sep="=", maxsplit=5), row.split("="))
    print(row.rsplit("=", 1), row.rsplit("="), "aaa".split("aa"), "aaa".rsplit("aa"), "aaa".rsplit("aa", 1))
    print("é=ü=ö".rsplit("=", 1), "名前:値:他".rsplit(":", 1), "a\u3000b c".rsplit(None, 1))
    print(row.partition("="), row.rpartition("="), row.partition("#"), row.rpartition("#"))
    print("ab::cd::ef".partition("::"), "ab::cd::ef".rpartition("::"), "é::ü".rpartition("::"))
    lines = "one\ntwo\r\nthree\rfour\x0bfive\x0c\x1c\x1d\x1e\x85six\u2028seven\u2029eight\n"
    print(lines.splitlines(), "".splitlines(), "\n".splitlines(), "x\n\ny".splitlines(), "tail".splitlines())
    key, _, value = "name: ann".partition(": ")
    print(key, value)
    for part in "a,b,,c".split(",", 2):
        print(part if part else "empty")  # noqa: FURB110
    for sep in ["", "-"]:
        try:
            print(row.rsplit(sep, 1), row.partition(sep), row.rpartition(sep), row.split(sep))
        except ValueError as e:
            print("ValueError:", e)


if __name__ == "__main__":
    main()
