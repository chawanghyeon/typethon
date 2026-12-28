from fastapi import FastAPI
from fastapi.temp_pydantic_v1_params import Body
from pydantic import BaseModel as BaseModelV2
from pydantic.v1 import BaseModel, validator


class Item(BaseModel):
    name: str
    description: str | None
    size: float = 1.0

    @validator("name")
    def shorter(cls, value: str) -> str:
        return value.strip()


class ItemV2(BaseModelV2):
    name: str
    description: str | None


app = FastAPI()


@app.post("/items/", response_model=ItemV2)
async def create_item(item: Item = Body(embed=True)) -> Item:
    return item
