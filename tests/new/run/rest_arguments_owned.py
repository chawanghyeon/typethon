from typethon import own

class A:
    def __init__(self, n: int) -> None:
        self.n: int = n

class B(A):
    pass

def one(xs: own[list[A]]) -> list[A]:
    return xs

def two(*xs: own[A]) -> list[A]:
    return list(xs)

def four(*xs: own[A]) -> list[A]:
    return list(xs)

def main() -> None:
    print(len(two()), len(two(B(2))), len(four(B(1))))

if __name__ == "__main__":
    main()
