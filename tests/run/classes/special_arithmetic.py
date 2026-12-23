class Vec:
    def __init__(self, x: int, y: int, tag: str) -> None:
        self.x: int = x
        self.y: int = y
        self.tag: str = tag

    def __add__(self, other: "Vec") -> "Vec":
        return Vec(self.x + other.x, self.y + other.y, self.tag + other.tag)

    def __sub__(self, other: "Vec") -> "Vec":
        return Vec(self.x - other.x, self.y - other.y, self.tag)

    def __mul__(self, k: int) -> "Vec":
        return Vec(self.x * k, self.y * k, self.tag * k)

    def __neg__(self) -> "Vec":
        return Vec(-self.x, -self.y, self.tag)

    def __repr__(self) -> str:
        return f"Vec({self.x}, {self.y}, {self.tag!r})"


def main() -> None:
    a, b = Vec(1, 2, "a"), Vec(3, 4, "b")
    print(a + b, b - a, a * 3, -a, a + b * 2 - a)


if __name__ == "__main__":
    main()
