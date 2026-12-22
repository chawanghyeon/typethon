from enum import Enum


class Planet(Enum):
    EARTH = (5.976e24, 6.37814e6)
    MARS = (6.421e23, 3.3972e6)

    def __init__(self, mass: float, radius: float) -> None:
        self.mass = mass
        self.radius = radius


def main() -> None:
    print(Planet((5.976e24, 6.37814e6)))


if __name__ == "__main__":
    main()
