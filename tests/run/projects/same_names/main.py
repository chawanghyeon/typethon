import geometry
import shapes


def area() -> int:
    return 1


def main() -> None:
    a = geometry.Box(2, 3)
    b = shapes.Box("xyz")
    print(a, b)
    print(geometry.area(a), shapes.area(b), area())
    print(geometry.LIMIT, shapes.LIMIT)


if __name__ == "__main__":
    main()
