def main() -> None:
    print(["\u200b", "\x85", "\xa0", "\u2028", "\ufeff", "\U0010ffff", "\ud7ff", "\xad", "\U000e0001"])
    print(("é", "\U0001f600", "a'b", 'a"b', "a'\"b", "\\", "\t\n\r\x00\x1b\x7f"))
    print({"\u0378": 1, "ok": 2})


if __name__ == "__main__":
    main()
