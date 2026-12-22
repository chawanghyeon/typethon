from enum import Enum

from fastapi import FastAPI, status
from pydantic import BaseModel

description = """
Config API helps you do awesome stuff.

## Items

You can **read items**.

## Users

You will be able to:

* **Create users** (_not implemented_).
"""

tags_metadata = [
    {
        "name": "items",
        "description": "Manage items. So _fancy_ they have their own docs.",
        "externalDocs": {"description": "Items external docs", "url": "https://fastapi.tiangolo.com/"},
    },
    {"name": "users", "description": "Operations with users."},
]


class Tags(Enum):
    items = "items"
    users = "users"


class Item(BaseModel):
    name: str
    description: str | None = None
    price: float
    tax: float | None = None
    tags: list[str] = []


app = FastAPI(
    title="Config App",
    summary="Deadpool's favorite app. Nuff said.",
    description=description,
    version="2.5.1",
    terms_of_service="http://example.com/terms/",
    contact={
        "name": "Deadpoolio the Amazing",
        "url": "http://x-force.example.com/contact/",
        "email": "dp@x.example.com",
    },
    license_info={"name": "Apache 2.0", "identifier": "MIT"},
    openapi_tags=tags_metadata,
    openapi_url="/api/v1/openapi.json",
    docs_url="/documentation",
    redoc_url=None,
)


@app.post(
    "/items/",
    response_model=Item,
    status_code=status.HTTP_201_CREATED,
    tags=[Tags.items],
    summary="Create an item",
    response_description="The created item",
)
async def create_item(item: Item) -> Item:
    """
    Create an item with all the information:

    - **name**: each item must have a name
    - **description**: a long description
    - **price**: required
    """
    return item


@app.get("/items/", tags=[Tags.items])
async def read_items() -> list[dict[str, str]]:
    return [{"name": "Foo", "price": "42"}]


@app.get("/users/", tags=[Tags.users])
async def read_users() -> list[dict[str, str]]:
    return [{"username": "johndoe"}]


@app.get("/elements/", tags=[Tags.items], deprecated=True)
async def read_elements() -> list[dict[str, str]]:
    return [{"item_id": "Foo"}]


@app.post("/pair/", operation_id="make_pair", tags=["items", "pairs"])
async def make_pair(left: Item, right: Item) -> dict[str, str]:
    return {"left": left.name, "right": right.name}


@app.get("/described/", description="Explicit description wins over the docstring", summary="Described")
async def described() -> dict[str, str]:
    """This docstring is not used."""
    return {"described": "yes"}


@app.get("/doc/")
async def read_doc() -> dict[str, str]:
    """
    Visible summary.

    More visible text.
    \f
    :param item: User input.
    """
    return {"doc": "ok"}


@app.get("/hidden/", include_in_schema=False)
async def hidden() -> dict[str, str]:
    return {"hidden": "yes"}
