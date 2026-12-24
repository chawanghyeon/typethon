INTS = [
    "",
    "d",
    "5",
    "<5",
    "^7",
    "*>6",
    "0<5",
    "<05",
    "=+6",
    "+",
    " ",
    "-",
    "05",
    "+05d",
    "x",
    "#x",
    "#X",
    "#010x",
    "#b",
    "o",
    ",",
    "_",
    "08,",
    "012_",
    "09_x",
    "06_x",
    "#012_x",
    "_b",
    ",.2f",
    ".3e",
    "%",
    ".1%",
    "g",
    "n",
    "c",
    "5c",
    "05c",
    "é^5",
    "5n",
    "z.1f",
]
FLOATS = [
    "",
    ".2f",
    ".0f",
    "10.3f",
    "<10.1f",
    "+.1f",
    " .1f",
    "e",
    ".3E",
    "g",
    ".3g",
    "#.3g",
    ".4",
    "n",
    "%",
    ".1%",
    ",",
    ",.2f",
    "_.1f",
    "012,",
    "010.1f",
    "015,.2f",
    "z.0f",
    "+z.1f",
    "z",
    "F",
    "G",
    "=+12.2f",
    "010",
    "010,",
]
TEXTS = ["", "s", "5", ">5", "^5", "*^5", ".2", "6.2", "05", "<05", "é>4s", ".0"]
WRONG = [
    "d ",
    "5.",
    ".",
    "q",
    "5q",
    "dd",
    "é",
    "5éx",
    ",_",
    "_,",
    ",x",
    "_c",
    ",n",
    ",c",
    ".2d",
    "s",
    "+c",
    "#c",
    "zd",
    "99999999999999999999",
    ".99999999999999999999f",
    "zz",
    " 5\n",
    "=5",
    "+",
    " ",
    "z",
    "#",
    ",",
    ",s",
    "f",
    "\x7f",
    ".3000000000f",
    "<<<",
    "5<5<",
]


def show_int(value: int, spec: str) -> None:
    try:
        print("int", value, repr(spec), repr(format(value, spec)))
    except (ValueError, OverflowError) as e:
        print("int", value, repr(spec), e)


def show_float(value: float, spec: str) -> None:
    try:
        print("float", value, repr(spec), repr(f"{value:{spec}}"))
    except ValueError as e:
        print("float", value, repr(spec), e)


def show_bool(value: bool, spec: str) -> None:
    try:
        print("bool", value, repr(spec), repr(format(value, spec)))
    except ValueError as e:
        print("bool", value, repr(spec), e)


def show_text(value: str, spec: str) -> None:
    try:
        print("str", value, repr(spec), repr(f"{value:{spec}}"))
    except ValueError as e:
        print("str", value, repr(spec), e)


def main() -> None:
    for n in [0, 65, 1234567, 45621]:
        for spec in INTS:
            show_int(n, spec)
    for spec in INTS[:33]:
        show_int(-1234, spec)
    for x in [0.0, -0.0, -0.04, 1234.5, 1e22, -2.5e-7, float("inf"), float("-inf"), float("nan")]:
        for spec in FLOATS:
            show_float(x, spec)
    for text in ["", "ab", "héllo wörld"]:
        for spec in TEXTS:
            show_text(text, spec)
    for spec in ["", "5", "d", "05", "s", "x"]:
        show_bool(True, spec)
    for spec in WRONG:
        show_int(5, spec)
        show_float(5.5, spec)
        show_text("ab", spec)
    show_int(-5, "c")


if __name__ == "__main__":
    main()
