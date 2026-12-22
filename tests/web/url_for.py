from fastapi import APIRouter, FastAPI, Request

app = FastAPI()
router = APIRouter(prefix="/v1")


@app.get("/items/{item_id}", name="item")
async def read_item(item_id: int) -> dict[str, int]:
    return {"item_id": item_id}


@app.get("/files/{file_path:path}")
async def read_file(file_path: str) -> dict[str, str]:
    return {"file_path": file_path}


@app.get("/users/{user}/posts/{post_id}")
async def read_post(user: str, post_id: int) -> dict[str, str]:
    return {"user": user, "post_id": str(post_id)}


@router.get("/tags/{tag}", name="tag")
async def read_tag(tag: str) -> dict[str, str]:
    return {"tag": tag}


@app.get("/links")
async def links(request: Request) -> dict[str, str]:
    return {
        "item": str(request.url_for("item", item_id=3)),
        "file": str(request.url_for("read_file", file_path="a/b c.txt")),
        "post": str(request.url_for("read_post", user="ann", post_id=7)),
        "tag": str(request.url_for("tag", tag="x")),
        "path": app.url_path_for("item", item_id=9),
        "router": router.url_path_for("tag", tag="y"),
        "from_url": request.url_for("item", item_id=1).path,
    }


@app.get("/bad/{value}")
async def bad(request: Request, value: str) -> dict[str, str]:
    return {"url": str(request.url_for("read_post", user=value, post_id=1))}


app.include_router(router, prefix="/api")
