from curve import area, rooms
from state import shown


def floor(number: float) -> int:
    return int(number) * 100 + 1


def cube(n: int) -> int:
    return pow(n, 3)


def main() -> None:
    print(pow(2, 10), area(1.5), cube(3))
    print([pow(k, 2) for k in range(4)], f"{pow(3, 4)}")
    print(floor(3.0), rooms(45.0), shown())


if __name__ == "__main__":
    main()
