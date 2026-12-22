import httpx
import requests


def main() -> None:
    print(httpx.get("http://127.0.0.1/").status_code, requests.get("http://127.0.0.1/").status_code)


if __name__ == "__main__":
    main()
