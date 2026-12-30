I = 7
X = 1
NOTHING = None


def show() -> None:
    print(I, X)


def count() -> None:
    global I
    for I in range(3):
        show()
    show()


def told(text: str) -> str:
    print("asked", text)
    return text


def wants() -> bool:
    print("flush asked")
    return True


def nothing(x: None) -> int:
    return 3


if __name__ == "__main__":
    count()
    X = 2
    for X in range(5, 7):
        show()
    print(1, 2, end=told("!\n"), sep=told("-"), flush=wants())
    print("yes") if X > 0 else print("no")
    print(nothing(None))
    print(853535961014006.25, 4503599627370497.5 / 8.0, 0.0001, 1e16, 1e15, 123456.789, -0.5, 1e-5)
