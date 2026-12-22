from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field


class Item(BaseModel):
    model_config = ConfigDict(validate_by_name=True)

    item_name: str = Field(alias="itemName", json_schema_extra={"x-note": "kept"})
    token: str = Field(default="t0k", repr=False, json_schema_extra={"writeOnly": True})
    price: float = Field(default=1.5, json_schema_extra={"examples": [2.5]})


app = FastAPI()


@app.post("/items")
async def create(item: Item) -> Item:
    return item


@app.get("/shown")
async def shown() -> str:
    return repr(Item(itemName="a"))
