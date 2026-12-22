from typing import Annotated

from pydantic import AnyUrl, BaseModel, HttpUrl, PostgresDsn, RedisDsn, UrlConstraints, ValidationError, WebsocketUrl


class Link(BaseModel):
    home: HttpUrl
    backup: HttpUrl | None = None
    tags: list[AnyUrl] = []
    db: PostgresDsn | None = None
    cache: RedisDsn | None = None
    hooks: dict[str, WebsocketUrl] = {}


class Remote(BaseModel):
    where: Annotated[AnyUrl, UrlConstraints(max_length=30, allowed_schemes=["ssh", "git"], default_port=22)]


def shown(url: HttpUrl) -> str:
    return f"{url} {url!r} {url.scheme} {url.host} {url.port} {url.path} {url.query} {url.fragment}"


def failed(text: str) -> str:
    try:
        return str(HttpUrl(text))
    except ValidationError as e:
        return str(e)


def parts(url: HttpUrl) -> str:
    return f"{url.username} {url.password} {url.unicode_host()} {url.unicode_string()} {len(url)}"


def main() -> None:
    for text in [
        "HTTP://Example.COM:80",
        "https://example.com:8443/a/b/../c/./d?q=1&r=a b#top",
        "http://user:pa%20ss@host.com:81/p",
        "https://münchen.de/straße?ü=1#é",
        "http://[::1]:8080/",
        "http://[2001:DB8:0:0:0:0:0:1]/",
        "http://192.168.0.1/",
        "http://0x7f.1/",
        "http://EXAMPLE.com/Path With Space",
        "http://example.com?a=b",
        "  http://example.com/x\t\n ",
        "http://example.com\\a\\b",
    ]:
        url = HttpUrl(text)
        print(shown(url))
        print(parts(url))
    print(failed(""))
    print(failed("not a url"))
    print(failed("ftp://example.com"))
    print(failed("http://"))
    print(failed("http://example.com:99999"))
    print(failed("http://[::1"))
    print(failed("http://256.1.1.1"))
    print(failed("http://example.com/" + "a" * 2100))
    print(HttpUrl("http://a.com") == HttpUrl("http://A.com/"), HttpUrl("http://a.com") == HttpUrl("http://b.com"))
    mail = AnyUrl("mailto:user@example.com")
    print(mail, mail.scheme, mail.host, mail.path, mail.port)
    custom = AnyUrl("custom://host:1234/x?y=1#z")
    print(custom, custom.host, custom.port, custom.path, custom.query, custom.fragment)
    db = PostgresDsn("postgresql+psycopg2://user:pass@localhost:5432/mydb?sslmode=require")
    print(db, repr(db), db.scheme, db.path, db.query, db.fragment)
    many = PostgresDsn("postgres://u:p@a:5432,b:5433/db")
    print(many, many.path, many.unicode_string())
    cache = RedisDsn("redis://localhost")
    print(cache, cache.host, cache.port, cache.path, cache.username, cache.password)
    print(RedisDsn("rediss://:secret@cache:6380/2"), RedisDsn("redis://"))
    ws = WebsocketUrl("WSS://Chat.example.com/room")
    print(ws, ws.port)
    ssh = Remote.model_validate_json('{"where": "ssh://git@host"}')
    print(ssh, ssh.where.port, ssh.where.host)
    for text in [
        '{"where": "http://host"}',
        '{"where": "ssh://git@host/" }',
        '{"where": "ssh://git@host/' + "x" * 20 + '"}',
    ]:
        try:
            print(Remote.model_validate_json(text))
        except ValidationError as e:
            print(e)
    link = Link.model_validate_json(
        '{"home": "http://EXAMPLE.com", "tags": ["x://y", "mailto:a@b.c"], "db": "postgres://u@h/d",'
        ' "hooks": {"a": "ws://h:80/s"}}'
    )
    print(repr(link))
    print(link.model_dump_json())
    print(link.model_dump_json(indent=2))
    again = Link.model_validate_json(link.model_dump_json())
    print(again == link, len(again.tags), again.tags[1].path)
    other = Link(home=HttpUrl("https://b.org"), backup=HttpUrl("https://c.org/x"), cache=RedisDsn("redis://h:1"))
    print(other.model_dump_json(exclude_none=True))
    for text in [
        '{"home": "nope"}',
        '{"home": "ftp://x.org", "backup": "http://" , "tags": ["bad"]}',
        '{"home": 5, "cache": "redis://h", "db": "mysql://h"}',
        '{"home": null}',
    ]:
        try:
            print(Link.model_validate_json(text))
        except ValidationError as e:
            print(e)


if __name__ == "__main__":
    main()
