class Carrier:
    def __init__(self, name: str) -> None:
        self.name = name

    def extras(self, value: float):
        return []

    def tags(self):
        return {}

    def quote(self, value: float):
        lines = [("base", 2.5)]
        lines.extend(self.extras(value))
        return lines


class Parcel(Carrier):
    def extras(self, value: float):
        found = []
        if value > 5:
            found.append(("insurance", value * 0.1))
        return found

    def tags(self):
        return {"kind": "parcel"}


class Road(Carrier):
    pass


def main() -> None:
    for carrier in [Parcel("p"), Road("r")]:
        print(carrier.name, carrier.quote(10.0), carrier.tags())


if __name__ == "__main__":
    main()
