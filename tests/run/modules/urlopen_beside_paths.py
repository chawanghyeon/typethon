import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import OpenerDirector, ProxyHandler, Request, build_opener


def fetched(opener: OpenerDirector, url: str) -> str:
    try:
        with opener.open(Request(url), timeout=1) as answer:
            return f"{answer.status} {answer.headers.get_content_type()}"
    except URLError as error:
        return str(error)


def fetched_at_once(opener: OpenerDirector, url: str) -> str:
    try:
        with opener.open(url) as answer:
            return f"{answer.status}"
    except URLError as error:
        return str(error)


def main() -> None:
    opener = urllib.request.build_opener(ProxyHandler({}))
    print(fetched(opener, "nothing://a.b/c"))
    print(fetched(build_opener(), "other://a.b/c"))
    print(fetched_at_once(opener, "nothing://d.e/f"))
    with TemporaryDirectory() as folder:
        path = Path(folder) / "a.txt"
        with path.open("w", encoding="utf-8") as out:
            out.write("one")
        with path.open() as source:
            print(source.read())


if __name__ == "__main__":
    main()
