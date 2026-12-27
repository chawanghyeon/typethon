class Shape:
    def __init__(self, name):
        self.name = name

    def label(self):
        return f"a {self.name}"


class Circle(Shape):
    def __init__(self, radius):
        super().__init__("circle")
        self.radius = radius

    @property
    def area(self):
        return 3.0 * self.radius * self.radius

    def grown(self, by):
        return Circle(self.radius + by)

    def __float__(self):
        return float(self.radius)

    def __getitem__(self, i):
        return self.name[i]


class Tag(str):
    __slots__ = ()


def unit():
    return Circle(1.0)
