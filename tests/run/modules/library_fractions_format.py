from fractions import Fraction


def written(value: Fraction, spec: str) -> str:
    try:
        return format(value, spec)
    except (ValueError, TypeError) as error:
        return f"{type(error).__name__}: {error}"


def in_templates(value: Fraction, width: int) -> str:
    try:
        return f"[{value:{width}.3f}] [{value:.2e}] " + "{:.2f}|{:>{}.1f}".format(value, -value, width)
    except TypeError as error:
        return str(error)


def main() -> None:
    values = [Fraction(1, 3), Fraction(-22, 7), Fraction(0), Fraction(1234567, 2), Fraction(1, 2000000)]
    specs = ["", ".2f", "+.3e", ".3g", "#.4G", ".1%", "012.2f", "*^14.1f", ",.2f", "_.0f", "z.0f", "<9.1F", "=+10.2f"]
    general = ["10", "<8", "^+9", "#", ",", "*>12_", "010"]
    wrong = ["d", ".f", "10.2", "<010.2f", "s"]
    for value in values:
        for spec in [*specs, *general, *wrong]:
            print(spec, written(value, spec))
    print(in_templates(Fraction(2, 3), 9), f"{values[0]}", "{} {!r}".format(values[1], values[2]))


if __name__ == "__main__":
    main()
