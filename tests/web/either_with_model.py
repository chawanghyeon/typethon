from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel

app = FastAPI()


class Page(BaseModel):
    title: str
    size: int = 3


class Stored(Page):
    secret: str = "hidden"


@app.get("/pages/{name}", response_model=Page)
async def read(name: str, response: Response) -> Page | RedirectResponse:
    if name == "old":
        return RedirectResponse("/pages/new", status_code=308)
    response.headers["ETag"] = '"1"'
    return Page(title=name)


@app.get("/stored", response_model=Page, response_model_exclude_unset=True)
def stored(moved: bool = False, empty: bool = False) -> Response | Stored | None:
    if moved:
        return Response(status_code=304)
    if empty:
        return JSONResponse({"title": 1, "more": True})
    return Stored(title="a", secret="b")


@app.get("/listed", response_model=list[Page])
def listed(raw: bool = False) -> list[Page] | Response:
    if raw:
        return Response("raw", media_type="text/plain")
    return [Page(title="x"), Page(title="y", size=1)]


@app.get("/none", response_model=Page | None)
def none(raw: bool = False) -> Page | Response | None:
    if raw:
        return JSONResponse(None, status_code=203)
    return None


@app.get("/only", response_model=Page, status_code=201)
def only() -> Response:
    return JSONResponse({"title": "only"})


@app.get("/words", response_model=dict[str, str])
async def words(teleport: bool = False) -> JSONResponse | dict[str, str]:
    if teleport:
        return JSONResponse(content={"message": "moved"})
    return {"message": "made"}
