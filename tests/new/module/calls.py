RATE = 1.5
NAME = "typethon"
COUNT = 3
ON = True
_hidden = 1


def add(a: int, b: int = 2) -> int:
    return a + b


def scale(x: float, *, by: float = RATE) -> float:
    return x * by


def is_big(n: int) -> bool:
    return n > 100


def flip(on: bool) -> bool:
    return not on


def echo(text: str) -> str:
    return text


def greet(name: str, /, times: int = 1) -> None:
    for i in range(times):
        print("hello", name, i, sep=", ")


def deep(n: int) -> int:
    return deep(n + 1) + 1


def refuse(n: int) -> int:
    if n > 3:
        raise ValueError("too many")
    return n


def _private() -> int:
    return _hidden
