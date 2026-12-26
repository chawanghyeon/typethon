def formatted(template: str) -> None:
    try:
        print(template.format(1, "ab", name=2.5))
    except (ValueError, KeyError, IndexError, TypeError) as e:
        print(type(e).__name__, e)


def mapped(template: str, values: dict[str, int]) -> None:
    try:
        print(template.format_map(values))
    except (ValueError, KeyError) as e:
        print(type(e).__name__, e)


def printed(template: str) -> None:
    try:
        print(template % (1, "ab", 2.5))
    except (ValueError, TypeError) as e:
        print(type(e).__name__, e)


def single(template: str, value: str) -> None:
    try:
        print(template % value)
    except (ValueError, TypeError) as e:
        print(type(e).__name__, e)


def keyed(template: str, values: dict[str, int]) -> None:
    try:
        print(template % values)
    except (ValueError, TypeError, KeyError) as e:
        print(type(e).__name__, e)


def main() -> None:
    for template in [
        "{",
        "}",
        "a}b",
        "{0",
        "{0!",
        "{0!r",
        "{0!rx}",
        "{0!z}",
        "{0{1}}",
        "{0:{1",
        "{} {0}",
        "{0} {}",
        "{2}",
        "{} {} {}",
        "{missing}",
        "{name:d}",
        "{1:d}",
        "{0:.2d}",
        "{1:=5}",
        "{0:{0:{0}}}",
        "{99999999999999999999}",
        "{0:99999999999999999999}",
    ]:
        formatted(template)
    values = {"a": 1}
    for template in ["{a} {a:>3}", "{b}", "{}", "{0}", "{a!q}"]:
        mapped(template, values)
    for template in [
        "%d %s",
        "%d %s %s %s",
        "%d %d %s",
        "%x %x %x",
        "%f %f %f",
        "%s %s %z",
        "%s %s %x",
        "%(a)s",
        "%",
        "%5",
        "%99999999999999999999d",
        "%.99999999999d",
        "%d %*d",
        "%5%",
        "%d %-% %s",
        "%d %s %.2%",
        "%d%%%s",
    ]:
        printed(template)
    for template in ["none", "%s %s", "%d", "%(k)s"]:
        single(template, "v")
    for template in ["%(a)s %(a)03d", "%(b)s", "%(a", "none", "%s", "%d", "%(a)s %s", "%(a)*d"]:
        keyed(template, values)


if __name__ == "__main__":
    main()
