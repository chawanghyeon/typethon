from fastapi import FastAPI, Response, status
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel

app = FastAPI()


class Item(BaseModel):
    id: str
    value: str


class Message(BaseModel):
    message: str


class Product(BaseModel):
    name: str
    size: int | None = None


stock: dict[str, Product] = {"foo": Product(name="Fighters", size=6), "bar": Product(name="Tenders", size=3)}

base_responses = {
    404: {"description": "Item not found"},
    302: {"description": "The item was moved"},
    403: {"description": "Not enough privileges"},
}


@app.get("/items/{item_id}", response_model=Item, responses={404: {"model": Message}})
async def read_item(item_id: str):  # noqa: ANN201
    if item_id == "foo":
        return {"id": "foo", "value": "there goes my hero"}
    return JSONResponse(status_code=404, content={"message": "Item not found"})


@app.get(
    "/image/{item_id}",
    response_model=Item,
    responses={200: {"content": {"image/png": {}}, "description": "Return the JSON item or an image."}},
)
async def read_image(item_id: str, img: bool | None = None):  # noqa: ANN201
    if img:
        return Response(content=b"\x89PNG fake image", media_type="image/png")
    return {"id": "foo", "value": "there goes my hero"}


@app.get("/combined/{item_id}", response_model=Item, responses={**base_responses, 200: {"content": {"image/png": {}}}})
async def read_combined(item_id: str):  # noqa: ANN201
    return {"id": item_id, "value": "combined"}


@app.get("/default/{item_id}", responses={"default": {"model": Message}, "4XX": {"description": "Client error"}})
async def read_default(item_id: str) -> dict[str, str]:
    return {"item_id": item_id}


@app.get("/cookie/")
async def create_cookie() -> JSONResponse:
    content = {"message": "Come to the dark side, we have cookies"}
    response = JSONResponse(content=content)
    response.set_cookie(key="fakesession", value="fake-cookie-session-value")
    return response


@app.get("/cookie-param/")
async def cookie_param(response: Response) -> dict[str, str]:
    response.set_cookie(key="fakesession", value="fake-cookie-session-value")
    return {"message": "Come to the dark side, we have cookies"}


@app.get("/headers-direct/")
async def headers_direct() -> JSONResponse:
    content = {"message": "Hello World"}
    headers = {"X-Cat-Dog": "alone in the world", "Content-Language": "en-US"}
    return JSONResponse(content=content, headers=headers)


@app.get("/headers-param/")
async def headers_param(response: Response) -> dict[str, str]:
    response.headers["X-Cat-Dog"] = "alone in the world"
    return {"message": "Hello World"}


@app.post("/status/{name}")
async def change_status(name: str, response: Response) -> dict[str, str]:
    if name not in stock:
        response.status_code = status.HTTP_201_CREATED
        return {"name": name, "created": "yes"}
    return {"name": name, "created": "no"}


@app.get("/page/", response_class=HTMLResponse)
async def read_page() -> str:
    return "<html><head><title>Some HTML in here</title></head><body><h1>Look ma! HTML!</h1></body></html>"


@app.get("/page-direct/")
async def read_page_direct() -> HTMLResponse:
    return HTMLResponse(content="<h1>Direct</h1>", status_code=202, headers={"X-Page": "direct"})


@app.get("/plain-direct/")
async def read_plain_direct() -> PlainTextResponse:
    return PlainTextResponse("Hello World", status_code=203)
