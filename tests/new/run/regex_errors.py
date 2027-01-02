import re


def main() -> None:
    for bad in ["(", "a**", "[z-a]", "(?P<n>a)(?P<n>b)", r"\1", "(?<=a+)b", "x{3,1}", "(?P=q)", "*a", "[", "(?z)"]:
        try:
            re.compile(bad)
        except re.error as err:
            print(bad, "|", err, "|", err.msg, err.pos, err.lineno, err.colno)


if __name__ == "__main__":
    main()
