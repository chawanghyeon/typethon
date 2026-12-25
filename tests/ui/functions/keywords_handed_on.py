from typing import Any


class Part:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Session:
    def request(self, method: str, url: str, timeout: float = 1.0, files: list[Part] | None = None) -> str:
        return f"{method} {url} {timeout} {files is None}"


class Api:
    def __init__(self) -> None:
        self.session: Session = Session()

    def get(self, url: str, **kwargs) -> str:
        return self.send("GET", url, **kwargs)

    def send(self, method: str, url: str, **kwargs) -> str:
        return self.session.request(method, url, **kwargs)


class Timed:
    def __init__(self) -> None:
        self.session: Session = Session()

    def fetch(self, url: str, **kwargs: Any) -> str:
        return self.session.request("GET", url, **kwargs)


def main() -> None:
    api = Api()
    print(api.get("/a"), api.send("PUT", "/b"))
    print(Timed().fetch("/c", timeout=2.0))


if __name__ == "__main__":
    main()
