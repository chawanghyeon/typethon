import httpx
import requests


def main() -> None:
    with requests.Session() as session:
        session.headers.update({"X-Old": "1"})
        for _ in range(2):
            try:
                print("requests", session.headers.pop("X-Old"))
            except KeyError as e:
                print("requests KeyError", e)
        print(session.headers.pop("X-Old", "none"))
    with httpx.Client(headers={"X-Old": "2"}) as client:
        for _ in range(2):
            try:
                print("httpx", client.headers.pop("X-Old"))
            except KeyError as e:
                print("httpx KeyError", e)
        print(client.headers.pop("X-Old", "none"))


if __name__ == "__main__":
    main()
