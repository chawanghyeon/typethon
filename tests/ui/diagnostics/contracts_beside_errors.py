import nntplib


class Outbox:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.sent: list[str] = []

    def mail(self, text: str) -> None:
        nntplib.SMTP("localhost").sendmail(self.name, [], text)
        self.sent.append(text)

    def renamed(self, name: str) -> None:
        if nntplib.valid(name):
            self.name = name


class Batch:
    def __init__(self, names: list[str]) -> None:
        self.names: list[str] = names
        self.server: str = nntplib.host()


def merged(into: list[str], more: list[str]) -> None:
    into += more
    print(nntplib.host())


def main() -> None:
    box = Outbox("a")
    box.renamed("b")
    names = [box.name]
    merged(names, box.sent)
    print(Batch(names).names)


if __name__ == "__main__":
    main()
