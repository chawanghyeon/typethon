from fastapi import FastAPI, Response

app = FastAPI()


@app.get("/cached")
async def cached(response: Response) -> None:
    response.status_code = 304


@app.get("/cached-items")
async def cached_items(response: Response, fresh: bool = False) -> dict[str, int]:
    response.headers["etag"] = "v1"
    if not fresh:
        response.status_code = 304
    return {"items": 3}


@app.delete("/gone", status_code=204)
async def gone(response: Response, tell: bool = False) -> None:
    if tell:
        response.status_code = 200


@app.post("/made", status_code=201)
async def made(response: Response) -> dict[str, str]:
    response.status_code = 202
    return {"made": "later"}


@app.api_route("/several", methods=["PUT", "GET", "get"], include_in_schema=False)
async def several() -> dict[str, str]:
    return {"several": "methods"}
