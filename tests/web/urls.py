from fastapi import FastAPI
from pydantic import AnyUrl, BaseModel, HttpUrl, PostgresDsn, RedisDsn

app = FastAPI()


class Bookmark(BaseModel):
    title: str
    link: HttpUrl
    mirror: HttpUrl | None = None
    related: list[AnyUrl] = []
    db: PostgresDsn | None = None
    cache: RedisDsn | None = None


@app.get("/fetch")
async def fetch(url: HttpUrl) -> dict[str, str]:
    return {"url": str(url), "host": url.host or "", "path": url.path or "", "query": url.query or ""}


@app.get("/open")
async def open_target(target: HttpUrl | None = None, db: PostgresDsn | None = None) -> dict[str, str]:
    return {"target": "none" if target is None else str(target), "db": "none" if db is None else db.path or ""}


@app.get("/any")
async def any_url(url: AnyUrl) -> dict[str, str]:
    return {"scheme": url.scheme, "port": str(url.port), "unicode": url.unicode_string()}


@app.post("/bookmarks")
async def create(bookmark: Bookmark) -> Bookmark:
    return bookmark


@app.post("/bookmarks/hosts")
async def hosts(bookmark: Bookmark) -> list[str]:
    return [bookmark.link.unicode_host() or "", str(bookmark.related[0]) if bookmark.related else ""]
