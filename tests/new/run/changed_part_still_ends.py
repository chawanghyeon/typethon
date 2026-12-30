class Tracked:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("end", self.name)


def work(stops: bool, both: bool) -> None:
    if stops:
        print("stops")
        return
    first = Tracked("first")
    if both:
        second = Tracked("second")
        second.name = "second, renamed"
    first.name = "first, renamed"
    print("works")


def main() -> None:
    work(True, False)
    work(False, False)
    work(False, True)


if __name__ == "__main__":
    main()
