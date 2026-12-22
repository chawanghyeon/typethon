from enum import StrEnum
from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Path, Query
from pydantic import BaseModel, Field

description = """
ChimichangApp API helps you do awesome stuff.

## Items

You can **read items**.

## Users

You will be able to:

* **Create users** (_not implemented_).
"""

tags_metadata = [
    {"name": "items", "description": "Manage items. So _fancy_ they have their own docs."},
    {"name": "users", "description": "Operations with users."},
]


class Kind(StrEnum):
    tool = "tool"
    toy = "toy"


class Item(BaseModel):
    name: str = Field(title="Item name", description="The name of the item", examples=["Hammer"])
    price: float = Field(gt=0, description="Price in dollars")
    kind: Kind = Kind.tool
    tags: list[str] = []
    note: str | None = None


class Message(BaseModel):
    message: str


app = FastAPI(
    title="ChimichangApp",
    summary="Deadpool's favorite app.",
    description=description,
    version="0.0.1",
    terms_of_service="http://example.com/terms/",
    contact={
        "name": "Deadpoolio the Amazing",
        "url": "http://x-force.example.com/contact/",
        "email": "dp@x-force.example.com",
    },
    license_info={"name": "Apache 2.0", "url": "https://www.apache.org/licenses/LICENSE-2.0.html"},
    openapi_tags=tags_metadata,
)


async def common(q: Annotated[str | None, Query(description="free text", max_length=30)] = None) -> str | None:
    return q


@app.post("/items/", tags=["items"], summary="Create an item", response_description="The created item", status_code=201)
async def create_item(item: Item) -> Item:
    """
    Create an item with all the information:

    - **name**: each item must have a name
    - **price**: required
    """
    return item


@app.get(
    "/items/{item_id}", tags=["items"], responses={404: {"model": Message, "description": "The item was not found"}}
)
async def read_item(
    item_id: Annotated[int, Path(title="The ID of the item", ge=1)],
    q: Annotated[str | None, Depends(common)],
    user_agent: Annotated[str | None, Header()] = None,
    session: Annotated[str | None, Cookie()] = None,
    kind: Kind = Kind.tool,
) -> Item:
    if item_id > 100:
        raise HTTPException(status_code=404, detail="Item not found")
    return Item(name=q or "default", price=1.5, kind=kind)


@app.get("/users/", tags=["users"], operation_id="list_all_users", deprecated=True)
async def read_users() -> list[Message]:
    return [Message(message="Rick"), Message(message="Morty")]


@app.get("/hidden", include_in_schema=False)
async def hidden() -> Message:
    return Message(message="hidden")


@app.get("/plain")
async def plain() -> dict[str, int]:
    return {"a": 1}
