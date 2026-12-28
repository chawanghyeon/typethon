import mimetypes


def guessed(url: str) -> str:
    try:
        return repr(mimetypes.guess_type(url))
    except ValueError as e:
        return f"{type(e).__name__}: {e}"


def main() -> None:
    for url in (
        "http://[::1]/a.html",
        "http://me@[::1]:80/a.html",
        "http://[::1/a.html",
        "http://::1]/a.html",
        "http://[nope]/a.html",
        "http://[127.0.0.1]/a.html",
        "http://x[::1]/a.html",
        "http://[::1]x/a.html",
        "http://[v1.a]/a.html",
        "http://[vz.a]/a.html",
        "//[nope]/a.html",
        "http://a\uff0fb/c.html",
        "http://b\u00fccher/c.html;v=1?q#f",
        "data:text/html;x,[nope]",
    ):
        print(url, guessed(url))


if __name__ == "__main__":
    main()
