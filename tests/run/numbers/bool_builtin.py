def main() -> None:
    zero = 0.0
    yes = zero < 1
    print(bool(3), bool(0), bool(-1), bool(2.5), bool(zero), bool(-zero), bool(yes), bool(not yes))
    print(bool(""), bool("a"), bool([0]), bool({"k": 1}))
    words = ["x"]
    flags = [bool(len(w) - 1) for w in words]
    print(flags, bool(words), bool(words[0]), bool(words[1:]))


if __name__ == "__main__":
    main()
