from typethon import inout
from typing import Self
class Counter:
    def __init__(self) -> None:
        self.n: int = 0

    def bump(self: inout[Self]) -> int:
        self.n += 1
        return self.n


def main() -> None:
    stack = [1, 2, 3]
    print("{} {}".format(stack, stack.pop()))
    print("%s %s" % (stack, stack.pop()))
    counter = Counter()
    print("{0.n} {1}".format(counter, counter.bump()))


if __name__ == "__main__":
    main()
