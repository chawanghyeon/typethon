class Agents:
    def __init__(self, name: str) -> None:
        self.name: str = name


def named(client: "Client") -> str:
    return client.key


class Client:
    def __init__(self, key: str) -> None:
        self.key: str = key
        self.agents: Agents = Agents(named(self))


def main() -> None:
    print(Client("k").agents.name)


if __name__ == "__main__":
    main()
