import tinypkg

NOTES: list[str] = []


class Mine(ValueError):
    pass


class Coded(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"code {code}")
        self.code: int = code


def note(text: str) -> int:
    global NOTES
    NOTES.append(text)
    return len(NOTES)


def converted() -> None:
    if tinypkg.Loud():
        print(tinypkg.Loud(), int(tinypkg.Loud()), float(tinypkg.Loud()), bool(tinypkg.Loud()))
    print(f"{tinypkg.Loud()} {tinypkg.Loud()!r}", str(tinypkg.Loud()), repr(tinypkg.Loud()), NOTES)


def caught(kind: str) -> str:
    try:
        if kind == "mine":
            raise Mine("own")
        if kind == "coded":
            raise Coded(3)
        if kind == "value":
            raise ValueError("plain")
    except tinypkg.Broad:
        return "broad"
    except tinypkg.Wide:
        return "wide"
    return "none"


def filled(count: int) -> None:
    try:
        print("<%s>" % tinypkg.apply(tuple, ["a"] * count))  # noqa: UP031
    except TypeError as e:
        print(e)


def looked_up() -> None:
    print(tinypkg.Meter().turn(tinypkg.vec(2, 3)[1]), tinypkg.Meter().turn(tinypkg.Meter().width))
    try:
        print(tinypkg.Meter().nope(tinypkg.vec(1)[0]))
    except AttributeError as e:
        print(e)


def name_of(key: str) -> str:
    name: str = tinypkg.found(key) or "nobody"
    return name


def port_of(key: str) -> int:
    port: int = tinypkg.found(key) or 80
    return port


def main() -> None:
    converted()
    print([caught(kind) for kind in ["none", "value", "mine", "coded"]])
    filled(1)
    filled(2)
    looked_up()
    print(name_of("ann"), name_of("empty"), name_of("missing"), port_of("web"), port_of("missing"))
