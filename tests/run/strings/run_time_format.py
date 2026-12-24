GREETING = "{} has {:>5}|"


class Settings:
    def __init__(self, template: str) -> None:
        self.template: str = template

    def line(self, name: str, count: int) -> str:
        return self.template.format(name, count)


def table(template: str, name: str, count: int, ratio: float) -> str:
    return template.format(name, count, ratio)


def by_name(template: str, who: str, n: int) -> str:
    return template.format(who=who, n=n)


def mixed(template: str, first: int, last: str | None) -> str:
    return template.format(first, last=last)


def main() -> None:
    template = "{} items"
    print(template.format(3))
    templates = [
        "",
        "plain",
        "{{}}",
        "{{{0}}}",
        "{} {} {}",
        "{2} {1} {0} {0}",
        "{0:>8}|{0:<8}|{0:^8}|{0:*^9}",
        "{1:05d} {1:+} {1:x} {1:#b} {1:,}",
        "{2:.2f} {2:10.3e} {2:g} {2:%}",
        "{0!r} {0!s} {0!a} {1!r:>6}",
        "{0:{1}}|",
        "{:>{}}|{}",
        "{0:.{1}}|",
        "\u00e9{0}\u2603",
    ]
    for text in templates:
        print(table(text, "h\u00e9", 7, 0.25))
    print(GREETING.format("Ada", 12))
    print(Settings("<{0}:{1:03}>").line("x", 5))
    print(by_name("{who} {n:04d} {who!r}", "Bob", 42))
    print(mixed("{} {last}", 1, None), mixed("{0} {last!r:>8}", 2, "z"), mixed("{last!s:>6}", 3, None))
    flags = [True, False]
    row = "{} {} {:d} {!r}"
    print(row.format(flags, (1, "a"), True, {"k": 1.5}))
    print(("{0}" + "-{1}").format(None, b"ab"))


if __name__ == "__main__":
    main()
