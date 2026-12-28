COUNT = 0
WIDTH = 3
PLACES = 1


def bump() -> int:
    global COUNT
    COUNT += 1
    print("bump", COUNT)
    return COUNT


def widen(n: int) -> int:
    global WIDTH
    WIDTH += 4
    return n


def finer(x: float) -> float:
    global PLACES
    PLACES += 2
    return x


class Gauge:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __str__(self) -> str:
        print("shown at", COUNT)
        return f"{self.name}={COUNT}"


def main() -> None:
    gauge = Gauge("g")
    print("%(a)s then %(b)s" % {"a": gauge, "b": bump()})
    print("%*s then %s" % (8, gauge, bump()))
    print("%s then %d" % (gauge, bump()))
    print("[%*d]" % (WIDTH, widen(7)))
    print("[%-*d] [%0*d]" % (WIDTH, widen(8), WIDTH, widen(9)))
    print("[%.*f] [%*.*f]" % (PLACES, finer(3.14159), WIDTH, PLACES, finer(2.71828)))
    size = -6
    print("[%*s] [%*d]" % (size, "ab", size, widen(5)), WIDTH, PLACES)
    print("[{:{}d}]".format(widen(1), WIDTH))


if __name__ == "__main__":
    main()
