import httpx


def main() -> None:
    for base in ("http://api.test/v1", "http://api.test/v1/", "http://api.test", "HTTP://API.test:80/a b"):
        with httpx.Client(base_url=base) as client:
            print(f"{client.base_url}users", str(client.base_url))


if __name__ == "__main__":
    main()
