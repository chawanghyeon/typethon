TICKETS: list[int] = []


def take_ticket() -> int:
    global TICKETS
    TICKETS.append(len(TICKETS) + 1)
    return len(TICKETS)


class Visitor:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def enter(self) -> None:
        self.ticket = take_ticket()

    def show(self) -> str:
        return f"{self.name} has {self.ticket}"


class Desk:
    number = take_ticket()

    def move(self) -> None:
        self.number = 0


def main() -> None:
    ann = Visitor("ann")
    bob = Visitor("bob")
    bob.enter()
    ann.enter()
    print(ann.show(), bob.show(), Desk().number, Desk().number)


if __name__ == "__main__":
    main()
