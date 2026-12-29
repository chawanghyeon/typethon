def paint(code, s):
    return f"<{code}>{s}"


COLORS = {
    "red": lambda s: paint("31", s),
    "dim": lambda s: paint("2", s),
}


def plain(s):
    return s


PLAIN = {"red": plain, "dim": plain}


def show(name, colors=None):
    colors = colors or PLAIN
    return f"{colors['red'](name)} {colors['dim'](str(len(name)))}"


def main():
    print(COLORS["red"]("a"))
    print(show("abc"))
    print(show("abc", COLORS))


if __name__ == "__main__":
    main()
