from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel


def custom_generate_unique_id(route: APIRoute) -> str:
    return f"{route.tags[0]}-{route.name}"


app = FastAPI(generate_unique_id_function=custom_generate_unique_id, default_response_class=PlainTextResponse)


class Item(BaseModel):
    name: str
    price: float


class ResponseMessage(BaseModel):
    message: str


router = APIRouter(prefix="/users", tags=["users"])


@app.post("/items/", response_model=ResponseMessage, response_class=JSONResponse, tags=["items"])
async def create_item(item: Item) -> dict[str, str]:
    return {"message": "Item received"}


@app.get("/items/", response_model=list[Item], response_class=JSONResponse, tags=["items"])
async def get_items() -> list[Item]:
    return [Item(name="Plumbus", price=3), Item(name="Portal Gun", price=9001)]


@router.get("/me", tags=["profile"])
async def read_me() -> str:
    return "me"


@app.get(
    "/extra/",
    tags=["items"],
    openapi_extra={
        "x-aperture-labs-portal": "blue",
        "responses": {"418": {"description": "teapot"}},
    },
)
async def read_extra() -> str:
    return "extra"


@app.post(
    "/raw/",
    tags=["items"],
    operation_id="raw_body",
    openapi_extra={
        "requestBody": {
            "content": {"application/json": {"schema": {"required": ["name"], "type": "object"}}},
            "required": True,
        }
    },
)
async def raw_body() -> str:
    return "raw"


app.include_router(router)
