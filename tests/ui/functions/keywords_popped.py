from typing import Any


class Part:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Session:
    def request(
        self,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
        timeout: float = 1.0,
        files: list[Part] | None = None,
    ) -> str:
        return f"{method} {url} {headers} {params} {timeout} {files is None}"


class Api:
    def __init__(self) -> None:
        self.session: Session = Session()
        self.timeout: float = 3.0

    def send(self, method: str, url: str, **kwargs: Any) -> str:
        kwargs.setdefault("timeout", self.timeout)
        query = dict(kwargs.pop("params", None) or {})
        query["v"] = "1"
        prefix = kwargs.pop("prefix", "/v1")
        accept: str = kwargs.pop("accept", "text/plain")
        return self.session.request(method, prefix + url, params=query, headers={"Accept": accept}, **kwargs)

    def item(self, name: str) -> str:
        return self.send("GET", "/item", params={"name": name})

    def items(self) -> str:
        return self.send("GET", "/items", params={"all": "yes"}, prefix="/v2")


class Plain:
    def __init__(self) -> None:
        self.session: Session = Session()

    def send(self, url: str, **kwargs: Any) -> str:
        return self.session.request("GET", url, **kwargs)

    def slow(self) -> str:
        return self.send("/slow", timeout=9.0)


def main() -> None:
    api = Api()
    print(api.item("a"))
    print(api.items())
    print(Plain().slow())


if __name__ == "__main__":
    main()
