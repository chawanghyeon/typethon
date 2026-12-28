def shown(template: str) -> None:
    try:
        print(ascii(template), template.format("a", "b"))
    except KeyError as e:
        print(ascii(template), "KeyError", ascii(e.args[0]))
    except (ValueError, IndexError) as e:
        print(ascii(template), type(e).__name__, ascii(str(e)))


def spaced(value: int, spec: str) -> str:
    return format(value, spec)


def label(units: dict[str, str]) -> str:
    return "{0[m\u00b2]}, {0[\u00b2]}, {0[\u00b3]:>6}".format(units)


def powers(names: dict[str, str]) -> str:
    return "{n\u00b2} {\u00b2}".format(**names)


def main() -> None:
    templates = ["{1}{0}", "{\u0661}{\u0660}", "{\u0661:>4}", "{}{\u0661}", "{\u0669}", "{\u00b2}", "{\u0661:>\u0664}"]
    for template in templates:
        shown(template)
    print("{\u0661}{\u0660}".format("a", "b"))
    print(spaced(5, "\u0663d"), spaced(5, "0\u0664"), f"{5:\u0663d}|")
    print(label({"m\u00b2": "area", "\u00b2": "square", "\u00b3": "cube"}))
    names = {"\u00b2": "square", "n\u00b2": "n square"}
    late = "".join(["{\u00b2}", " {n\u00b2}"])
    print(late.format(**names), powers(names))


if __name__ == "__main__":
    main()
