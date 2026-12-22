import httpx


def main() -> None:
    client = httpx.Client(timeout=httpx.Timeout(5.0))
    print(client.get("http://127.0.0.1/").status_code)


if __name__ == "__main__":
    main()
