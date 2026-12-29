from typing import Any


class Session:
    def request(self, method, url, headers=None, timeout=None, **kwargs):
        return {"method": method, "url": url, "headers": headers or {}, "timeout": timeout, "extra": kwargs}


class Api:
    def __init__(self, base_url: str):
        self.base_url = base_url
        self.session = Session()

    def call(self, method: str, path: str, **kwargs) -> Any:
        return self.session.request(method, self.base_url + path, timeout=5, **kwargs)

    def get(self, path, params=None):
        return self.call("GET", path, params=params)

    def post(self, path, payload):
        return self.call("POST", path, json=payload)


def main():
    api = Api("http://x")
    print(api.get("/a"))
    print(api.post("/b", {"n": 1, "s": ["x"]}))


if __name__ == "__main__":
    main()
