def grade(score: int) -> str:
    return "%c: %d points" % (69 - score // 25, score)


def refused(code: int) -> str:
    try:
        return "[%c]" % code
    except OverflowError as e:
        return str(e)


def main() -> None:
    print("%d %s %c" % (7, "seven", 233), "%c%c" % ("a", 98), "%5c|%-3c|" % (65, "z"))
    print(grade(30), grade(100), "%c" % 9731)
    print("%a %a" % ("é", ["ü", "o"]), "%(letter)c is %(code)d" % {"letter": 120, "code": 120})
    print(refused(97), refused(-1), "%%c %s" % "kept")


if __name__ == "__main__":
    main()
