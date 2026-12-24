import httpx
import requests
from requests.adapters import HTTPAdapter


def main() -> None:
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=3))
    print(httpx.HTTPTransport(retries=3), requests.packages)


if __name__ == "__main__":
    main()
