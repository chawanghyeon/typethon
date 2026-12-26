import requests


def asked(url: str, proxy: str) -> None:
    try:
        requests.get(url, proxies={"http": proxy} if proxy else None, timeout=1)
    except requests.exceptions.InvalidSchema as e:
        print("schema", e)
    except requests.exceptions.MissingSchema as e:
        print("missing", e)
    except requests.exceptions.InvalidURL as e:
        print("url", e)


def main() -> None:
    for url in ("api.example/bot1:a/send", "api.example/send", "ftp://api.example/a", "localhost:80/a", "/a", ""):
        asked(url, "")
    for proxy in ("http://", "http:///a"):
        asked("http://api.example/", proxy)


if __name__ == "__main__":
    main()
