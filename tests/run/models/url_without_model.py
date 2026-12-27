from pydantic import HttpUrl, ValidationError


def host(text: str) -> str:
    try:
        return str(HttpUrl(text).host)
    except ValidationError:
        return "none"


def main() -> None:
    print(host("https://example.com/a"), host("nothing"))


if __name__ == "__main__":
    main()
