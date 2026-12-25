class Sensor:
    def value(self, data: list[int], *args, **kwargs) -> int:
        return data[0]


def scaled(x: int, *args, factor: int = 2) -> int:
    return x * factor


def main() -> None:
    print(Sensor().value([4]), scaled(2, factor=3))


if __name__ == "__main__":
    main()
