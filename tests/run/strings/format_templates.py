class Point:
    def __init__(self, x: int, y: int) -> None:
        self.x: int = x
        self.y: int = y


def main() -> None:
    n, name, ratio = 3, "pear", 2.0 / 3
    xs = [10, 20]
    d = {"k": 5}
    p = Point(1, 2)
    print("{} items of {:>6}|".format(n, name), "{0}-{1}-{0}".format(n, name), "{x}/{y}".format(x=n, y=name))
    print("{0.x},{0.y} {1[1]} {2[k]}".format(p, xs, d), "{!r} {:.3f} {:+05d}".format(name, ratio, n))
    print("%d left" % n, "%s=%s" % (name, n), "%5.1f|%-4d|%04d|%x|%#o|%e" % (ratio, n, n, 255, 8, ratio))
    print("%r %5s|%-6s|%.2s %% done" % (name, n, name, name), "%s" % xs, "%i%%" % 50, "%+d % d" % (n, n))
    print("{{}} {}".format(True), "%s and %d" % (True, True), "%g" % 1e20)


if __name__ == "__main__":
    main()
