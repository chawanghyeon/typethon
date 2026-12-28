import httpx
import requests


def of_httpx() -> None:
    with httpx.Client(cookies={"c": "0"}) as client:
        client.cookies.set("a", "1", domain="x.test")
        client.cookies.set("a", "2", domain="y.test")
        client.cookies.set("b", "3")
        print(client.cookies.get("b"), client.cookies.get("none"), client.cookies.get("none", "-"), len(client.cookies))
        for step in ("get", "default", "item", "in"):
            try:
                if step == "get":
                    print(client.cookies.get("a"))
                elif step == "default":
                    print(client.cookies.get("a", "-"))
                elif step == "item":
                    print(client.cookies["a"])
                else:
                    print("a" in client.cookies)
            except httpx.CookieConflict as e:
                print(step, repr(e))
        print([(cookie.name, cookie.value, cookie.domain) for cookie in client.cookies.jar])


def of_requests() -> None:
    with requests.Session() as session:
        session.cookies.set("a", "1", domain="x.test")
        session.cookies.set("a", "2", domain="y.test")
        session.cookies.set("b", "3")
        print("a" in session.cookies, "b" in session.cookies, "c" in session.cookies, session.cookies["b"])
        for name in ("b", "a"):
            try:
                print(session.cookies.get(name))
                print(session.cookies[name])
            except RuntimeError as e:
                print(type(e).__name__, e)
        print(session.cookies.items(), session.cookies.get_dict())


def main() -> None:
    of_httpx()
    of_requests()


if __name__ == "__main__":
    main()
