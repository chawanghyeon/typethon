import httpx
import requests


def main() -> None:
    with httpx.Client(headers={"X-Mine": "1"}) as client:
        print(client.headers["User-Agent"], client.headers.get("user-agent"))
    with requests.Session() as session:
        print(session.headers["User-Agent"])


if __name__ == "__main__":
    main()
