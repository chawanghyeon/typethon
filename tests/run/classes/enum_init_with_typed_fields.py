from enum import Enum


class Zone(Enum):
    REST = (0.0, "rest")
    EASY = (0.6, "easy")

    def __init__(self, floor: float, label: str) -> None:
        self.floor: float = floor
        self.label: str = label

    def shown(self) -> str:
        return f"{self.label} from {self.floor:.0%}"


def main() -> None:
    print(Zone.EASY.floor, Zone.REST.label, [zone.shown() for zone in Zone])


if __name__ == "__main__":
    main()
