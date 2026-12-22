from collections.abc import Callable


class Greeter:
    def __call__(self, name: str) -> str:
        return "hi " + name


class Plain:
    def hello(self) -> str:
        return "plain"


def double(x: int) -> int:
    return x * 2


def describe(f: Callable[[int], int]) -> str:
    return "callable" if callable(f) else "not callable"


def main() -> None:
    g = Greeter()
    p = Plain()
    print(callable(double), callable(g), callable(p), callable(3), callable("x"))
    print(describe(double), g("bob"))
    if callable(g):
        print("greeter is callable")
    if not callable(p):
        print("plain is not")


if __name__ == "__main__":
    main()
