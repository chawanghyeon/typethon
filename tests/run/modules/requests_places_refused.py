import requests

URLS = (
    "http://127.0.0.1:99999/a?b=c",
    "http://127.0.0.1:123456/",
    "http://127.0.0.1:port/",
    "http://a b/",
    "http://a b:x/",
    "http://a%zz/",
    "http://[::1/",
    "http:///path",
    "http:nothing",
    "http://*.test/",
    "http://user@/x",
    "example.test:80a/x",
    "example.test:80/x",
    "/only/a/path",
    "",
    "  nowhere",
    "ftp://a.test/x",
    "mailto:a@b.test",
    "httpx://a.test/x",
)


def main() -> None:
    for url in URLS:
        try:
            requests.get(url, timeout=1)
        except (requests.RequestException, ValueError) as e:
            print(type(e).__name__, e)


if __name__ == "__main__":
    main()
