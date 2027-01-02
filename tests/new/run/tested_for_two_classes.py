class Shape:
    def __init__(self, n: int) -> None:
        self.n: int = n

class Round(Shape):
    def __init__(self, n: int, r: float) -> None:
        super().__init__(n)
        self.r: float = r

class Circle(Round):
    pass

class Ball(Round):
    pass

class Box(Shape):
    pass

def look(s: Shape) -> str:
    if isinstance(s, (Circle, Ball)):
        return f"round {s.r}"
    if isinstance(s, (Circle, Box)):
        return f"other {s.n}"
    return "none"

def main() -> None:
    for s in [Circle(1, 2.0), Ball(2, 3.0), Box(3), Shape(4)]:
        print(look(s))

if __name__ == "__main__":
    main()
