def number(value: int, spec: str) -> None:
    try:
        print(ascii(spec), repr(format(value, spec)))
    except ValueError as e:
        print(ascii(spec), "ValueError", ascii(str(e)))


def fraction(value: float, spec: str) -> None:
    try:
        print(ascii(spec), repr(f"{value:{spec}}"))
    except ValueError as e:
        print(ascii(spec), "ValueError", ascii(str(e)))


def filled(template: str) -> None:
    try:
        print(ascii(template), template.format("a", "b"))
    except (ValueError, KeyError, IndexError) as e:
        print(ascii(template), type(e).__name__, ascii(str(e)))


def printed(template: str) -> None:
    try:
        print(ascii(template), template % 5)
    except ValueError as e:
        print(ascii(template), "ValueError", ascii(str(e)))


def main() -> None:
    for spec in ["3", "\u0663", "*>1\u0662d", "0\u0665", "\u06605", "\u0663" * 20, "\u00b2", "\u0663\u00b2"]:
        number(5, spec)
    for spec in [".\u0663f", "\uff18.2f", "1\u0660.\u0661", ".\u00b2f"]:
        fraction(2.5, spec)
    for template in [
        "{\u0661}{\u0660}",
        "{0\u0661}",
        "{\u0662}",
        "{\u00b2}",
        "{\u0660}{}",
        "{}{\u0661}",
        "{0:\u0663}|",
    ]:
        filled(template)
    printed("%3d")
    printed("%\u0663d")
    print(f"[{5:\u0663}] [{2.5:.\u0663f}]", "{\u0661}{\u0660}".format("a", "b"))


if __name__ == "__main__":
    main()
