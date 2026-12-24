from fastapi import FastAPI, Response, status
from fastapi.responses import RedirectResponse

app = FastAPI()

registry: dict[str, str] = {}


@app.post("/items/", status_code=status.HTTP_201_CREATED)
async def create_item(name: str) -> dict[str, str]:
    return {"name": name}


@app.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(item_id: int) -> None:
    return None


@app.get("/accepted", status_code=202)
async def accepted() -> dict[str, str]:
    return {"status": "accepted"}


@app.get("/teapot", status_code=418)
async def teapot() -> dict[str, str]:
    return {"detail": "short and stout"}


@app.put("/upsert/{key}")
async def upsert(key: str, value: str, response: Response) -> dict[str, str]:
    global registry
    if key not in registry:
        registry[key] = value
        response.status_code = status.HTTP_201_CREATED
    else:
        registry[key] = value
    return {"key": key, "value": registry[key]}


@app.get("/moved")
async def moved() -> RedirectResponse:
    return RedirectResponse(url="/accepted", status_code=status.HTTP_301_MOVED_PERMANENTLY)


@app.get("/see-other")
async def see_other() -> RedirectResponse:
    return RedirectResponse(url="/accepted?from=other", status_code=303)


@app.get("/default-redirect")
async def default_redirect() -> RedirectResponse:
    return RedirectResponse(url="/한글 path?q=a b")


@app.get("/no-content", status_code=204)
async def no_content() -> None:
    return None


@app.get("/reset", status_code=205)
async def reset() -> Response:
    return Response(status_code=205)
