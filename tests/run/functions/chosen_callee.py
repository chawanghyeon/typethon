import math


class Plain:
    def __init__(self, host: str, port: int = 80) -> None:
        self.text: str = f"plain {host}:{port}"

    def show(self) -> str:
        return self.text


class Secure(Plain):
    def __init__(self, host: str, port: int = 443) -> None:
        super().__init__(host, port)
        self.text = f"secure {host}:{port}"


def double(n: int) -> int:
    return n * 2


def negate(n: int) -> int:
    return -n


def asked(answer: bool) -> bool:
    print("asked")
    return answer


def connect(tls: bool, host: str) -> str:
    cls = Secure if tls else Plain
    text = cls(host).show()
    return f"{text}, {cls(host, port=1).show()}"


def applied(kind: str, xs: list[int]) -> list[int]:
    step = double if kind == "double" else negate if kind == "negate" else abs
    found: list[int] = []
    for x in xs:
        found.append(step(step(x)))
    return found


class Missing(Exception):
    pass


class Refused(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(f"refused {name}")
        self.name: str = name


def open_door(name: str, known: bool) -> None:
    kind = Refused if known else Missing
    if name != "":
        raise kind(name)
    print("open")


def parsed(text: str, strict: bool) -> int:
    error = ValueError if strict else KeyError
    if not text.isdigit():
        raise error(text)
    return int(text)


def whole(x: float, up: bool) -> int:
    rounded = math.ceil if up else math.floor
    return rounded(x)


def raised(name: str, known: bool) -> None:
    try:
        open_door(name, known)
        print(parsed(name + "1", known), parsed("x", known))
    except (Missing, Refused, ValueError, KeyError) as exc:
        print("caught", exc)


def main() -> None:
    print(connect(True, "a"), connect(False, "b"))
    for kind in ("double", "negate", "abs"):
        print(applied(kind, [1, -2]))
    change = double if asked(True) else negate
    print(change(4), change(5), [change(n) for n in range(3)])
    for known in (True, False):
        raised("a", known)
        raised("", known)
    print(whole(1.5, True), whole(1.5, False))


if __name__ == "__main__":
    main()
