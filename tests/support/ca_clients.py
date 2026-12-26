import sys

import requests


def asked(session: requests.Session, port: str, verify: bool | None) -> None:
    try:
        print(session.get(f"https://localhost:{port}/", verify=verify, timeout=5).status_code)
    except requests.exceptions.SSLError:
        print("SSLError")
    except OSError as e:
        print(e)


def main() -> None:
    session = requests.Session()
    asked(session, sys.argv[1], None)
    asked(session, sys.argv[1], True)
    asked(session, sys.argv[1], False)
    session.trust_env = False
    asked(session, sys.argv[1], None)


if __name__ == "__main__":
    main()
