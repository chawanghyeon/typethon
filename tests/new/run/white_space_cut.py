def main() -> None:
    for t in ["", " ", "a", " a", "a ", " a b \t", "\x1c\x1fa\x1d", "  é ", " \u3000x\u3000", "   "]:
        print([t.strip(), t.lstrip(), t.rstrip(), t.strip("a "), t[1:], t[:-1]])


if __name__ == "__main__":
    main()
