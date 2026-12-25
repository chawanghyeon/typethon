class Getter:
    def url(self, key: str) -> str:
        return self.path + "/" + key

    def fetch(self, key: str) -> str:
        return self.request(self.url(key))


class Cities(Getter):
    def __init__(self) -> None:
        self.path: str = "cities"

    def request(self, url: str) -> str:
        return "GET " + url


class Settings:
    def configure(self, name: str) -> None:
        self.name = name


class Report:
    def rows(self) -> int:
        return 3

    def table(self) -> int:
        made = {"rows": self.rows}
        return len(made)


def main() -> None:
    print(Cities().fetch("a"), Report().table())


if __name__ == "__main__":
    main()
