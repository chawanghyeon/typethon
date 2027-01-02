from collections.abc import Callable
from functools import partial

class A:
    def __init__(self, n: int, text: str = "-", *, flag: bool = False) -> None:
        self.n: int = n
        self.text: str = text
        self.flag: bool = flag

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.n}, {self.text}, {self.flag})"

class B(A):
    pass

def made(how: Callable[[int], A]) -> list[A]:
    return [how(1), how(2)]

def main() -> None:
    print(made(partial(A, flag=True)))
    print(made(partial(B, text="t")))
    one = partial(A, 3)
    print(one())

if __name__ == "__main__":
    main()
