class A:
    def name(self) -> str:
        return "a"


class B(A):
    def name(self) -> str:
        return "b"


class C(A):
    def name(self) -> str:
        return "c"


def show(a: A | None) -> str:
    return "none" if a is None else a.name()


def both(x: B | C | None) -> str:
    return show(x)


def main() -> None:
    b: B | None = B()
    print(show(b), show(None), both(C()), both(None))
    a: A | None = b
    print(show(a))


if __name__ == "__main__":
    main()
