import sys

xs = [1]
del xs


class A:
    y = 1
    z = 2
    del y

    def __getstate__(self):
        return {}

    def __setstate__(self, state):
        pass



    def __reduce__(self):
        return (A, ())

    def __sizeof__(self):
        return 1

    def __dir__(self):
        return []

    def __bytes__(self):
        return b""


class E(Exception):
    msg = ""
    opt = ""

    def __init__(self, msg: str, opt: str = "") -> None:
        self.msg = msg
        self.opt = opt
        Exception.__init__(self, msg, opt)

    def __str__(self) -> str:
        return self.msg


class P:
    size = 0
    level: int = 3
    LIMIT: int = 10

    def grow(self) -> None:
        self.size = self.size + 1

    def get(self) -> int:
        return self.level + self.LIMIT


def main() -> None:
    p = P()
    p.grow()
    print(p.size, p.get(), A.z)
    print(E("a").msg)


if __name__ == "__main__":
    main()
