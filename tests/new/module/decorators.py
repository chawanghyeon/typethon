import tinypkg
from tinypkg import App

app = App("one")
_other = tinypkg.App("two")


@app.command()
def plain(name: str, times: int = 2) -> list[str]:
    return [name] * times


@app.command("second")
@app.command("first")
def both(d: dict[str, int], rate: float | None = None) -> int:
    global COUNTS
    COUNTS["both"] = len(d)
    return sum(d.values()) + int(rate or 0.0)


@app.note
def noted(n: int) -> int:
    return n * LATE


@_other.command()
def marked(n: int = 3) -> None:
    if n < 0:
        raise tinypkg.CodedError("below", n)
    if n > 9:
        raise ValueError(str(n))
    print("marked", n)


app.join(_other)


def _early() -> int:
    return LATE


_told: str = tinypkg.caught(lambda: _early())
print(_told[:9])
LATE = len("four")
print(tinypkg.caught(lambda: _early()))

COUNTS: dict[str, int] = {}


def _failing(n: int) -> str:
    try:
        app.run("marked", n)
    except (tinypkg.CodedError, ValueError) as e:
        return f"{type(e).__name__} {e}"
    return "none"


def main() -> None:
    said: list[str] = app.run("plain", "x")
    total: int = app.run("second", {"a": 1, "b": 2}, 1.5)
    last: int = noted(4)
    again: list[str] = plain("y", 1)
    print(said, total, last, COUNTS, again)
    print([_failing(n) for n in (-1, 1, 10)])
