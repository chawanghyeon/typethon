def report(values: dict[str, float]) -> str:
    return "f = %(f(x)).1f, g = %(g(f(x), 1))06.2f, %()s" % values


def finished(values: dict[str, str]) -> list[str]:
    return ["done" % values, "100%% done" % values, "%%(user)s" % values, "none" % ()]


def counted(items: list[int]) -> str:
    return "items" % items


def main() -> None:
    print(report({"f(x)": 2.5, "g(f(x), 1)": 7.0, "": 1.5}))
    print("%((a))s and %(b(()))d" % {"(a)": "x", "b(())": 3})
    print(finished({"user": "kim"}), counted([1, 2]), "done" % {"user": 1})


if __name__ == "__main__":
    main()
