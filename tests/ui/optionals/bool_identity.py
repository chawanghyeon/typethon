class Wrapper:
    def __init__(self, hyphens: bool) -> None:
        self.hyphens: bool = hyphens


def main() -> None:
    w = Wrapper(True)
    a, b = True, False
    if w.hyphens is True:
        print("on")
    if (a or b) is True:
        print("either")
    if a is not False:
        print("still on")
    if b is False or a:
        print("off")


if __name__ == "__main__":
    main()
