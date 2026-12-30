def main() -> None:
    pair = (1, 2)
    print("{} {}".format(1), "{a}".format(b=1), "%s and %s" % ("a", "b", "c"), "%d" % "x")
    print("%x" % 2.5, "%y" % 1, "%s" % pair, "%(a)s" % {"b": 1}, "{0} {}".format(1, 2), "}".format(1))


if __name__ == "__main__":
    main()
