from urllib.error import HTTPError, URLError
from urllib.request import urlopen


class Offline(URLError):
    pass


def shown(error: Exception) -> str:
    return f"{error!r} {error}"


def main() -> None:
    try:
        raise URLError("gone")
    except URLError as e:
        print(repr(e), e.args, e, e.reason, shown(e))
    try:
        raise Offline("no 'net'")
    except OSError as e:
        print(repr(e), e, shown(e))
    for url in ("foo://a.test/x", "http:///x"):
        try:
            urlopen(url)
        except HTTPError as e:
            print("answered", e)
        except URLError as e:
            print(repr(e), e.args)
            print(e)


if __name__ == "__main__":
    main()
