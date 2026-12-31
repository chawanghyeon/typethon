class A:
    def __init__(self, n: str) -> None:
        self.n: str = n
    def __del__(self) -> None:
        print("end", self.n)


def names(all: list[A]) -> list[str]:
    return [a.n for a in all]


def one(a: A) -> str:
    return a.n


def count(all: list[A]) -> int:
    return len(all)


def main() -> None:
    x = names([A("a")])
    print("1", x)
    print(names([A("b")]))
    print(names([A("c")])[0])
    print(len(names([A("d")])))
    print(one(A("e")))
    print(count([A("f")]))
    y = count([A("g")]) + count([A("h")])
    print(y)


if __name__ == "__main__":
    main()
