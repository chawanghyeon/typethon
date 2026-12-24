def one(template: str, value: int) -> str:
    return template % value


def real(template: str, value: float) -> str:
    return template % value


def text(template: str, value: str) -> str:
    return template % value


def three(template: str, name: str, count: int, ratio: float) -> str:
    return template % (name, count, ratio)


def starred(template: str, width: int, places: int, value: float) -> str:
    return template % (width, places, value)


def main() -> None:
    for template in [
        "%d",
        "%5d|",
        "%-5d|",
        "%05d",
        "%+d",
        "% d",
        "%.4d",
        "%8.4d|",
        "%x",
        "%#x",
        "%#010X",
        "%o",
        "%#o",
        "%i",
        "%u",
        "%ld",
        "%s",
        "%r",
        "%f",
        "%.1f",
        "%e",
        "%g",
        "100%% of %d",
    ]:
        print(one(template, 42), one(template, -7))
    print(one("%c%%", 9731))
    for template in ["%f", "%.2f", "%+.1f", "%08.3f", "%-9.2f|", "%e", "%G", "%#.3g", "%s", "%r", "%d"]:
        print(real(template, 3.14159), real(template, -1234567.5))
    for template in ["%s", "%r", "%a", "%5s|", "%-5s|", "%.1s", "%5.1s|", "%05s|"]:
        print(text(template, "\u00e9b"))
    print(text("%c|%%", "\u00e9"))
    print(three("%s: %3d (%.1f%%)", "Ada", 7, 99.5))
    print(starred("%*.*f|", 8, 2, 3.14159), starred("%*.*f|", -8, 1, 3.14159), starred("%*.*f|", 0, -1, 2.5))
    print(one("%s %%", 1), "%s".strip() % True, "".join(["%s", "-%s"]) % (None, [1, 2]))
    empty = "nothing"
    print(empty % ())


if __name__ == "__main__":
    main()
