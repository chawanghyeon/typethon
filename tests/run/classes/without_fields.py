from typethon import own


class Greeter:
    def greet(self, name: str) -> str:
        return f"hi {name}"


class Polite(Greeter):
    def greet(self, name: str) -> str:
        return super().greet(name) + "!"

    @staticmethod
    def make() -> "Polite":
        return Polite()


class Marker:
    pass


class Service:
    def __init__(self, greeter: own[Greeter]) -> None:
        self.greeter: Greeter = greeter
        self.marker: Marker = Marker()

    def run(self) -> str:
        return self.greeter.greet("bob")


def meet(g: Greeter) -> str:
    return g.greet("ann")


def main() -> None:
    print(Greeter().greet("x"), Polite.make().greet("y"), meet(Polite()), meet(Greeter()))
    greeters = [Greeter(), Greeter()]
    greeters.append(Greeter())
    print(len(greeters), greeters[1].greet("z"), Service(Greeter()).run())
    print({"k": Greeter()}["k"].greet("w"))


if __name__ == "__main__":
    main()
