class Client:
    def __init__(self, name, count, limit):
        self.count = count
        self.limit = limit
        self.names = {name: 1.5}

    def told(self) -> str:
        return f"{self.count} {self.limit} {self.names}"


def main() -> None:
    client = Client("a", 2, 3)
    print(client.told())


if __name__ == "__main__":
    main()
