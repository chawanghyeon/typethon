import time
from datetime import datetime


def read(text: str, form: str) -> None:
    try:
        print(ascii(text), datetime.strptime(text, form), time.strptime(text, form).tm_year)
    except ValueError as e:
        print(ascii(text), "ValueError", ascii(str(e)))


def main() -> None:
    read("\u039f\u0394\u039f\u03a3 2024", "\u03bf\u03b4\u03bf\u03c2 %Y")
    read("\u03bf\u03b4\u03bf\u03c2 2024", "\u03bf\u03b4\u03bf\u03c3 %Y")
    read("5\u00b5s 2024", "5\u03bcs %Y")
    read("5\u039cs 2024", "5\u00b5s %Y")
    read("\u017fun 2024", "sun %Y")
    read("\u212a 2024", "k %Y")
    read("\u0131 2024", "i %Y")
    read("\u1e9b 2024", "\u1e61 %Y")
    read("\u03d1 2024", "\u0398 %Y")
    read("\u01c5 2024", "\u01c6 %Y")
    print(datetime.strptime("\u0130 2024", "i %Y"))
    read("\u0438 2024", "\u0439 %Y")


if __name__ == "__main__":
    main()
