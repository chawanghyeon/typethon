import collections
import datetime
import os


def f(d: "datetime.date", x: "int | None" = None) -> "str":
    return str(d) + str(x)


def h(c: "collections.OrderedDict[str, int]") -> int:
    return len(c)


def g(e: "os.DirEntry[str]") -> "str":
    return e.name


def main() -> None:
    print(f(datetime.date(2020, 1, 2)), h(collections.OrderedDict([("a", 1)])))
    print([g(e) for e in os.scandir(".") if g(e) == ".."])


if __name__ == "__main__":
    main()
