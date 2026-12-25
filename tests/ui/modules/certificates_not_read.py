import ssl

import httpx
import requests


def main() -> None:
    ssl._create_default_https_context = ssl._create_unverified_context
    session = requests.Session()
    session.verify = "ca.pem"
    print(requests.get("https://127.0.0.1:9/", verify="ca.pem").status_code)
    print(httpx.get("https://127.0.0.1:9/", verify="ca.pem").status_code)
    with httpx.Client(verify=ssl.create_default_context(cafile="ca.pem")) as client:
        print(client.get("https://127.0.0.1:9/").status_code)


if __name__ == "__main__":
    main()
