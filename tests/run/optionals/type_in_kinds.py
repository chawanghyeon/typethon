from typing import Any


class A:
    pass


class B(A):
    pass


def f(x: int | str | float) -> str:
    if type(x) in (int, float):
        return "num"
    return "text"


def g(x: Any) -> bool:  # noqa: ANN401
    return type(x) in (int, str)


def main() -> None:
    print(f(1), f("a"), f(1.5), g(1), g(True), g("a"))


if __name__ == "__main__":
    main()
