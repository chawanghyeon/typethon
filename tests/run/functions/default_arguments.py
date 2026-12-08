from dataclasses import dataclass

STEP = 2


@dataclass
class Box:
    width: int
    height: int = 1
    label: str = "box"

    def scaled(self, by: int = STEP, label: str | None = None) -> "Box":
        name = str(self.label) if label is None else str(label)
        return Box(self.width * by, self.height * by, name)


def greet(name: str, greeting: str = "hello", times: int = 1) -> str:
    return (greeting + " ") * (times - 1) + greeting + ", " + name


def shift(xs: list[int], by: int = STEP, start: int | None = None) -> list[int]:
    first = 0 if start is None else start
    return [x + by for x in xs[first:]]


def main() -> None:
    print(greet("ann"))
    print(greet("bob", "hi"))
    print(greet("cy", times=3))
    print(greet(greeting="hey", name="di"))
    print(shift([1, 2, 3]))
    print(shift([1, 2, 3], start=1))
    print(shift([1, 2, 3], 10, 2))
    print(Box(3))
    print(Box(3, label="crate"))
    print(Box(height=4, width=2))
    print(Box(1, 2).scaled())
    print(Box(1, 2).scaled(label="big", by=5))


if __name__ == "__main__":
    main()
