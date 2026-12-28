import requests


def main() -> None:
    for url in ("bob's/page", "http:///bob's", "http:///plain"):
        try:
            requests.get(url, timeout=1)
        except requests.exceptions.MissingSchema as e:
            print("missing", e)
        except requests.exceptions.InvalidURL as e:
            print("url", e)


if __name__ == "__main__":
    main()
