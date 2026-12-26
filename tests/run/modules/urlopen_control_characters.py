import http.client
from urllib.error import URLError
from urllib.request import Request, urlopen

HOSTS = ("http://localhost:1/a b", "http://local host:1/a", "http://localhost:1/a?x=1 2#f g", "http://localhost:1/a\tb")


def main() -> None:
    for url in (*HOSTS, " http://localhost:1/a ", "http://localhost:1/a\x7f"):
        try:
            with urlopen(Request(url, headers={"X-Key": "k"}), timeout=1) as answer:
                print(answer.status)
        except URLError:
            print("refused")
        except http.client.InvalidURL as error:
            print("invalid", error)


if __name__ == "__main__":
    main()
