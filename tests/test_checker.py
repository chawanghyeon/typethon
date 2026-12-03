import pytest
from helpers import compile_error, source

from typethon import driver

ERRORS = [
    ("def main() -> None:\n    x = 1\n    x = 'a'", 3, "cannot assign str to `x` of type int"),
    (
        "def f(x) -> None:\n    pass\ndef main() -> None:\n    pass",
        1,
        "parameter `x` needs a type annotation",
    ),
    ("def main():\n    pass", 1, "needs a return annotation"),
    ("def main() -> None:\n    x = 1 + 2.0", 2, "cannot mix int and float"),
    ("def main() -> None:\n    if 1:\n        pass", 2, "a condition must be bool, got int"),
    ("def main() -> None:\n    xs = []", 2, "cannot infer the type of `[]`"),
    ("def main() -> None:\n    print(y)", 2, "`y` is not defined"),
    ("def f() -> int:\n    return 'a'\ndef main() -> None:\n    pass", 2, "must return int, got str"),
    ("def f(x: int) -> None:\n    pass\ndef main() -> None:\n    f('a')", 4, "argument 1 of `f` must be int"),
    ("def main() -> None:\n    x = [1, 'a']", 2, "list elements must share one type"),
    ("class P:\n    x: int\ndef main() -> None:\n    p = P(1)\n    print(p.y)", 5, "`P` has no field `y`"),
    ("class P:\n    p: P\ndef main() -> None:\n    pass", 1, "contains itself by value"),
    ("def f(xs: inout[list[int]]) -> None:\n    pass\ndef main() -> None:\n    f([1])", 4, "inout argument"),
    ("def main() -> None:\n    x = 1\n    y = x.copy()", 3, "copied automatically"),
    ("x = 1\ndef main() -> None:\n    pass", 1, "only def, class, imports"),
    ("def f() -> None:\n    pass", 1, "missing `def main() -> None`"),
]


@pytest.mark.parametrize(("code", "line", "message"), ERRORS)
def test_rejects(code: str, line: int, message: str) -> None:
    error = compile_error(code)
    assert message in error.message
    assert error.line == line


def test_accepts_python_compatible_header() -> None:
    driver.check(
        source(
            """
            from __future__ import annotations

            import math
            from dataclasses import dataclass

            from typethon import inout


            @dataclass
            class Point:
                x: float
                y: float


            def scale(p: inout[Point], k: float) -> None:
                p.x *= k
                p.y = p.y * k


            def norm(p: Point) -> float:
                return math.sqrt(p.x * p.x + p.y * p.y)


            def main() -> None:
                p = Point(3.0, 4.0)
                scale(p, 2.0)
                names: list[str] = []
                names.append("a")
                for n in names:
                    print(n, len(n))
                for i in range(len(names)):
                    print(i)
                print(norm(p) if p.x > 0.0 else 0.0)


            if __name__ == "__main__":
                main()
            """
        )
    )
