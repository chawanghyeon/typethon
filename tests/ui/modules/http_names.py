from http import cookies
from http.client import HTTPConnection
from http.server import HTTPServer


def main() -> None:
    print(HTTPConnection("example.com"))


if __name__ == "__main__":
    main()
