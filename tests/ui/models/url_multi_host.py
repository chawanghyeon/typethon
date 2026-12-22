from pydantic import BaseModel, HttpUrl, PostgresDsn, UrlConstraints


class Link(BaseModel):
    home: HttpUrl


def main() -> None:
    db = PostgresDsn("postgres://u@h1,h2/d")
    print(db.host)
    print(db.hosts())
    print(Link(home="http://example.com"))
    print(UrlConstraints(max_length=3))


if __name__ == "__main__":
    main()
