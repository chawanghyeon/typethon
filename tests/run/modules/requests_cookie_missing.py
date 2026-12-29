import requests


def main() -> None:
    with requests.Session() as session:
        session.cookies.set("a", "1", domain="x.test")
        for name in ("a", "b's"):
            try:
                print(session.cookies[name])
            except KeyError as e:
                print("KeyError", e)


if __name__ == "__main__":
    main()
