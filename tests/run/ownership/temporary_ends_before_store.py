total = 1


class Loud:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def value(self) -> int:
        return self.n

    def __del__(self) -> None:
        global total
        total = 100
        print("del", self.n)


def seen(loud: Loud) -> int:
    print("seen", loud.n)
    return loud.n


def main() -> None:
    global total
    total += Loud(5).value()
    print(total)
    total = seen(Loud(6))
    print(total)
    print(Loud(7).value(), seen(Loud(8)))
    kept = Loud(9)
    print("end", kept.value())


if __name__ == "__main__":
    main()
