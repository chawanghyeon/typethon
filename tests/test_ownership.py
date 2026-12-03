import pytest
from helpers import compile_error, source

from typethon import driver

PRELUDE = """
class Box:
    items: list[int]
    name: str
def take(xs: own[list[int]]) -> None:
    pass
def grow(xs: inout[list[int]]) -> None:
    xs.append(1)
def both(xs: inout[list[int]], ys: list[int]) -> None:
    pass
def look(xs: list[int]) -> int:
    return len(xs)
"""

ERRORS = [
    ("xs = [1]\n    take(xs)\n    print(xs)", "`xs` was moved at line"),
    ("xs = [1]\n    ys = xs\n    grow(xs)", "`xs` was moved at line"),
    ("xs = [1]\n    both(xs, xs)", "passed as inout and also passed again"),
    ("xs = [1]\n    for x in xs:\n        grow(xs)", "cannot change `xs` while looping over it"),
    ("xs = [1]\n    for x in xs:\n        xs.append(x)", "cannot change `xs` while looping over it"),
    ("xs = [1]\n    while True:\n        take(xs)", "was moved at line"),
    ("xs = [1]\n    if len(xs) > 0:\n        take(xs)\n    print(xs)", "was moved at line"),
    ("if True:\n        y = 1\n    print(y)", "`y` is used before it is assigned"),
    ("b = Box([1], 'a')\n    ys = b.items", "cannot move out of a field"),
    ("b = Box([1], 'a')\n    zs = [b.items[0]]\n    names = [b.name]", "cannot move out of a field"),
    ("xs = [[1]]\n    for x in xs:\n        ys = x", "cannot move out of loop variable `x`"),
    ("xs = [1]\n    both(xs, [look(xs)])\n    take(xs)", None),
]


def program(body: str) -> str:
    return source(PRELUDE) + "def main() -> None:\n    " + body + "\n"


@pytest.mark.parametrize(("body", "message"), ERRORS)
def test_main_body(body: str, message: str | None) -> None:
    if message is None:
        driver.check(program(body))
        return
    error = compile_error(program(body))
    assert message in error.message


FUNC_ERRORS = [
    ("def f(xs: list[int]) -> None:\n    xs.append(1)", "cannot change read-only parameter `xs`"),
    ("def f(xs: list[int]) -> list[int]:\n    return xs", "cannot move out of read parameter `xs`"),
    ("def f(xs: inout[list[int]]) -> list[int]:\n    return xs", "cannot move out of inout parameter `xs`"),
    ("def f(x: int) -> int:\n    if x > 0:\n        return 1", "can reach its end without returning"),
    ("def f(xs: list[int]) -> None:\n    xs = [2]", "cannot change read-only parameter"),
    ("def f(xs: inout[list[int]], ys: list[int]) -> None:\n    f(xs, xs)", "passed as inout and also passed again"),
    ("def f(xs: own[list[int]]) -> None:\n    take(xs)\n    take(xs)", "`xs` was moved at line"),
]


@pytest.mark.parametrize(("code", "message"), FUNC_ERRORS)
def test_function(code: str, message: str) -> None:
    error = compile_error(source(PRELUDE) + code + "\ndef main() -> None:\n    pass\n")
    assert message in error.message


def test_accepts_reassigning_a_copy_parameter() -> None:
    driver.check(
        source(PRELUDE)
        + "def f(n: int) -> int:\n    n += 1\n    n = n * 2\n    return n\ndef main() -> None:\n    pass\n"
    )


def test_accepts_moves_reassignment_and_copies() -> None:
    driver.check(
        program(
            """xs = [1]
    ys = xs.copy()
    take(xs)
    xs = [2]
    grow(xs)
    for y in ys:
        print(y)
    ys.append(look(ys))
    while len(xs) < 5:
        zs = [3]
        take(zs)
        grow(xs)
    b = Box(xs, "box")
    print(b.items[0], b.name)"""
        )
    )
