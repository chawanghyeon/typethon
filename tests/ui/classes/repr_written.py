class Entry:
    def __init__(self, name: str, port: int) -> None:
        self.name: str = name
        self.port: int = port


class Host:
    def __init__(self, address: str) -> None:
        self.address: str = address
        self.first_seen_on: str = "monday"
        self.last_seen_on: str = "friday"
        self.entries: list[Entry] = []

    def add(self, name: str) -> None:
        self.entries.append(Entry(name, len(self.entries)))


def parse(text: str) -> list[Host]:
    return [Host(line) for line in text.splitlines()]


def main() -> None:
    host = Host("a")
    host.add("ssh")
    print(parse(""), len(host.entries))


if __name__ == "__main__":
    main()
