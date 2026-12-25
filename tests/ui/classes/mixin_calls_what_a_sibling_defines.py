class Reads:
    def user(self, name: str) -> str:
        return self.request("GET", self.path + name)


class Writes:
    def add(self, name: str) -> str:
        return self.send(name)


class Counts:
    def total(self) -> int:
        return self.size() + 1


class Base:
    def size(self) -> int:
        return 2


class Client(Reads, Writes):
    path = "/users/"

    def request(self, verb: str, path: str, tries: int = 3) -> str:
        return f"{verb} {path} {tries}"

    def send(self, name: str) -> str:
        return "sent " + name


class Other(Writes):
    def send(self, name: str, loud: bool = False) -> str:
        return name.upper() if loud else name


class Counted(Counts, Base):
    pass


def main() -> None:
    client = Client()
    print(client.user("ann"), client.add("bob"), Other().add("cy"), Counted().total())


if __name__ == "__main__":
    main()
