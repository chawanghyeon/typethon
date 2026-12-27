from typethon import own


class Client:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def require(self, org: str | None = None) -> str:
        return org or self.name

    def repeated(self, times: int) -> str:
        return self.name * times


class Config:
    def __init__(self, text) -> None:
        self.words: list[str] = self.parsed(text)

    @staticmethod
    def parsed(text: str) -> list[str]:
        return text.split()


class Report:
    def __init__(self, client: own[Client]) -> None:
        self.client: Client = client

    def again(self, times) -> str:
        return self.client.repeated(times)


def org_of(client: Client, org=None) -> str:
    return client.require(org)


def first_word(text) -> str:
    return Config.parsed(text)[0]


def main() -> None:
    print(org_of(Client("acme")))
    print(Report(Client("b")).client.name)


if __name__ == "__main__":
    main()
