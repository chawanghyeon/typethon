class Stack:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.last = None
        self.items = []
        self.seen = set()
        self.count = {}

    def push(self, item: int):
        self.last = item
        self.items.append(item)
        self.seen.add(item)
        self.count[str(item)] = 1

    def top(self):
        if not self.items:
            return None
        return self.items[-1]


class Named(Stack):
    def __init__(self) -> None:
        super().__init__("named")
        self.lines = []

    def note(self, line: str):
        if line not in self.lines:
            self.lines.append(line)


class Unfilled:
    def __init__(self) -> None:
        self.things = []

    def size(self) -> int:
        return len(self.things)


class Mixed:
    def __init__(self) -> None:
        self.value = None

    def number(self):
        self.value = 1

    def text(self):
        self.value = "one"


def main() -> None:
    named = Named()
    named.push(3)
    named.note("x")
    print(named.name, named.top(), named.last, len(named.seen), named.count, named.lines)
    print(Unfilled().size())
    mixed = Mixed()
    mixed.number()
    mixed.text()
    print(mixed.value)


if __name__ == "__main__":
    main()
