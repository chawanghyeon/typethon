from fastapi import FastAPI
from fastapi.responses import UJSONResponse
from pydantic import BaseModel

app = FastAPI()


class Link(BaseModel):
    url: str
    title: str
    tags: list[str]


@app.get("/items/", response_class=UJSONResponse)
async def read_items() -> list[dict[str, str]]:
    return [{"item_id": "Foo"}]


@app.get("/untyped/", response_class=UJSONResponse)
async def read_untyped():
    return [{"item_id": "Foo", "path/key": "a/b"}]


@app.get("/paths/", response_class=UJSONResponse)
async def read_paths() -> list[dict[str, str]]:
    return [
        {"path": "/usr/local/bin", "name": "한글 é €"},
        {"text": 'tab\there\nnew "quoted" \\ back \x01 end', "empty": ""},
    ]


@app.get("/links/{name}", response_class=UJSONResponse)
async def read_link(name: str) -> Link:
    return Link(url=f"https://example.com/{name}", title=name, tags=["a/b", "c"])


@app.get("/nested/", response_class=UJSONResponse)
async def read_nested() -> dict[str, list[list[int]]]:
    return {"grid": [[1, 2], [3], []], "none": []}


@app.get("/plain/")
async def read_plain() -> list[dict[str, str]]:
    return [{"path": "/usr/local/bin"}]
