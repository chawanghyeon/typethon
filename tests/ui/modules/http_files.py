import httpx
import requests


def send(url: str, count: int) -> None:
    requests.post(url, files={"count": count})
    httpx.post(url, files={"f": ("n.txt", count)})


def main() -> None:
    send("http://localhost/", 1)


if __name__ == "__main__":
    main()
