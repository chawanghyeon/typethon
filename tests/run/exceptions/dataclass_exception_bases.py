from dataclasses import dataclass


@dataclass
class Plain(Exception):
    name: str
    n: int = 1


@dataclass(eq=False)
class Base(Exception):
    code: int


@dataclass
class Child(Base):
    why: str = "none"

    def __str__(self) -> str:
        return f"{self.code}: {self.why}"


def raised(n: int) -> None:
    if n == 0:
        raise Plain("p")
    if n == 1:
        raise Plain(name="q", n=3)
    if n == 2:
        raise Plain("r", 4)
    if n == 3:
        raise Child(5)
    raise Child(6, why="x")


def main() -> None:
    for n in range(5):
        try:
            raised(n)
        except Plain as e:
            print(str(e), repr(e), e.name, e.n)
        except Base as e:
            print(str(e), e.code)


if __name__ == "__main__":
    main()
