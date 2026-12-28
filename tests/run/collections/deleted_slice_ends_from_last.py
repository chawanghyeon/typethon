class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("del", self.name)


def made(names: str) -> list[Guard]:
    return [Guard(name) for name in names]


def names_of(items: list[Guard]) -> str:
    return "".join([item.name for item in items])


def deleted() -> None:
    xs = made("abcde")
    del xs[1:4]
    print("plain", names_of(xs))
    del xs[1:1]
    print("nothing", names_of(xs))


def stepped() -> None:
    ys = made("pqrst")
    del ys[::2]
    print("stepped", names_of(ys))


def backward() -> None:
    zs = made("klmno")
    del zs[::-2]
    print("backward", names_of(zs))
    zs[:1] = made("LM")
    print("replaced", names_of(zs))


def whole() -> None:
    ws = made("uvw")
    del ws[:]
    print("whole", len(ws))


def main() -> None:
    deleted()
    stepped()
    backward()
    whole()


if __name__ == "__main__":
    main()
