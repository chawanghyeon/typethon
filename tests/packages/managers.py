import tinypkg

NOTES: list[str] = []


class Missing(Exception):
    pass


class Coded(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"code {code}")
        self.code: int = code


def note(text: str) -> int:
    global NOTES
    NOTES.append(text)
    return len(NOTES)


def quiet(n: int) -> None:
    with tinypkg.guard("quiet", ValueError):
        if n:
            raise ValueError(f"no {n}")


def with_else(kind: str) -> str:
    try:
        with tinypkg.guard("else", ValueError):
            if kind == "key":
                raise KeyError(kind)
            raise ValueError(kind)
    except KeyError as e:
        return f"key {e}"
    else:
        return "else"


def noted(fails: bool) -> int:
    with tinypkg.Noted("n"):
        if fails:
            raise ValueError("hidden")
    return len(NOTES)


def hides(own: int) -> str:
    said = "hidden"
    with tinypkg.guard("own", (Missing, Coded, KeyError)):
        if own == 1:
            raise Missing("m")
        if own == 2:
            raise Coded(own)
        said = "reached"
    return said


def entered(kind: str) -> None:
    try:
        if kind == "half":
            with tinypkg.apply(tinypkg.Half):
                print("in half")
        if kind == "leaves":
            with tinypkg.apply(tinypkg.Leaves):
                print("in leaves")
        if kind == "waits":
            with tinypkg.apply(tinypkg.Waits):
                print("in waits")
        if kind == "plain":
            with tinypkg.box(1):
                print("in box")
    except TypeError as e:
        print(e)


def unusual() -> int:
    with tinypkg.Still():
        print("in still")
    with tinypkg.Classy():
        print("in classy")
    with tinypkg.Asking("normal", None):
        print("in asking")
    try:
        with tinypkg.Asking("raise", None):
            raise Missing("shown")
    except Missing as e:
        print("went through", e)
    with tinypkg.Asking("return", None):
        return 1


def main() -> None:
    quiet(0)
    quiet(1)
    print(with_else("key"), with_else("value"))
    print(noted(False), noted(True), NOTES)
    print(hides(0), hides(1), hides(2))
    entered("half")
    entered("leaves")
    entered("waits")
    entered("plain")
    print(unusual())
