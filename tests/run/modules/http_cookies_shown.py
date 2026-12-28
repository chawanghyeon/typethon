import httpx
import requests


def main() -> None:
    with httpx.Client(cookies={"a": "1"}) as client:
        print(client.cookies)
        client.cookies.set("b", "2", domain="x.test", path="/p")
        print(repr(client.cookies))
        print(f"{client.cookies}", len(client.cookies))
        client.cookies.clear()
        print(client.cookies)
    with requests.Session() as session:
        session.cookies.set("b", "2", domain="x.test", path="/p")
        print(session.cookies)


if __name__ == "__main__":
    main()
