class Base(Exception):
    def __init__(self, text: str, code: int) -> None:
        super().__init__(text)
        self.code: int = code


class Leaf(Base):
    pass


class Named(Base):
    def __init__(self, name: str) -> None:
        super().__init__(f"{name} is taken", 7)
        self.name: str = name
        self.seen: list[int] = [1, 2]


class Inner(Named):
    pass


def fail(n: int) -> None:
    if n == 0:
        raise Leaf("leaf", 1)
    if n == 1:
        raise Named("ann")
    if n == 2:
        raise Inner("bob")
    raise Base("base", 3)


def shown(n: int) -> str:
    try:
        fail(n)
    except Base as e:
        if isinstance(e, Named):
            return f"{e.name} {e.code} {e.seen} {e}"
        if isinstance(e, Leaf) or e.code == 3:
            return f"plain {e.code}"
        raise
    return "none"


def again(n: int) -> None:
    try:
        try:
            fail(n)
        except Base as e:
            if not isinstance(e, Leaf):
                raise
            print("held", e.code)
    except Named as e:
        print("outer", e.name, isinstance(e, Inner), isinstance(e, Leaf))
    except Base as e:
        print("base", isinstance(e, (Named, Leaf)), isinstance(e, Base), isinstance(e, ValueError))


def main() -> None:
    for n in range(4):
        print(shown(n))
        again(n)


if __name__ == "__main__":
    main()
