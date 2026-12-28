def request(method: str, url: str, timeout: float = 1.0, retries: int = 0) -> str:
    return f"{method} {url} {timeout} {retries}"


def send(method, url, **kwargs):
    kwargs.setdefault("timeout", 3.0)
    return request(method, url, **kwargs)


def tried(method: str, url: str, **kwargs) -> str:
    retries = kwargs.pop("retries", 3)
    text = request(method, url, **kwargs)
    return f"{text} retries={retries}"


def get(url: str, **kwargs) -> str:
    return tried("GET", url, **kwargs)


def main() -> None:
    print(send("GET", "/a"))
    print(send("PUT", "/b", timeout=9.0))
    print(send("GET", "/c", retries=2))
    print(get("/a"))
    print(get("/b", retries=5))
    print(get("/c", timeout=2.0))


if __name__ == "__main__":
    main()
