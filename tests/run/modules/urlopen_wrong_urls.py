from urllib.error import URLError
from urllib.request import Request, urlopen


def opened(url: str) -> str:
    try:
        with urlopen(url, timeout=1) as answer:
            return str(answer.status)
    except URLError as error:
        return f"URLError {error} {error.reason}"
    except ValueError as error:
        return f"ValueError {error}"


def main() -> None:
    for url in ["llm-server/v1/messages", "/tools", "", "gopher://a/b", "localhost:1/x", "MAILTO:a@b.c"]:
        print(opened(url))
    try:
        Request("no scheme", method="POST")
    except ValueError as error:
        print(error)


if __name__ == "__main__":
    main()
