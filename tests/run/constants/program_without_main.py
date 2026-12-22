from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int


def norm(p: Point) -> int:
    return p.x * p.x + p.y * p.y


points = [Point(1, 2), Point(3, 4)]
words = ["one", "two"]

for point in points:
    print(norm(point))

for word in words:
    words_upper = word.upper()
    print(words_upper)

assert len(points) == 2, "two points"
print("done", words)
