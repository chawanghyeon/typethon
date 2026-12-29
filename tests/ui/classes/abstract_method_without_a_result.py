from abc import ABC, abstractmethod


class Carrier(ABC):
    def __init__(self, name, fuel=0.0):
        self.name = name
        self.fuel = fuel

    @abstractmethod
    def base(self, kilos):
        ...

    def quote(self, kilos: float):
        return self.base(kilos) * (1 + self.fuel)


class Parcel(Carrier):
    def base(self, kilos):
        for limit, price in [(2, 4.99), (5, 6.99)]:
            if kilos <= limit:
                return price
        return 9.5


class Road(Carrier):
    def base(self, kilos):
        return kilos * 0.5


def cheapest(carriers, kilos: float):
    best = None
    for carrier in carriers:
        price = carrier.quote(kilos)
        if best is None or price < best:
            best = price
    return best


def main() -> None:
    print(cheapest([Parcel("p"), Road("r", 0.1)], 3.0))


if __name__ == "__main__":
    main()
