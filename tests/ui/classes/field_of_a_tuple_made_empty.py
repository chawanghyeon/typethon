from dataclasses import dataclass


@dataclass
class Usher:
    name: str
    away: tuple = ()
    also: tuple = (1, 2)


@dataclass
class Basket:
    goods: tuple = ()

    def add(self, name, price):
        return Basket(self.goods + ((name, price),))


def main():
    us = [Usher("a", ("Tue", "Wed")), Usher("b", ("Tue",)), Usher("c")]
    for u in us:
        print(u.name, len(u.away), "Tue" in u.away, u.also)
    print(Basket().add("x", 1).add("y", 2))


if __name__ == "__main__":
    main()
