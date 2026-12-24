from typing import Annotated

from fastapi import Body, FastAPI, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel

app = FastAPI()


class Product(BaseModel):
    name: str
    size: int | None = None


stock: dict[str, Product] = {"foo": Product(name="Fighters", size=6), "bar": Product(name="Tenders", size=3)}


@app.put("/stock/{item_id}")
async def upsert_item(item_id: str, name: Annotated[str, Body()], size: Annotated[int | None, Body()] = None):  # noqa: ANN201
    global stock
    if item_id in stock:
        stock[item_id] = Product(name=name, size=size)
        return stock[item_id]
    product = Product(name=name, size=size)
    response = JSONResponse(status_code=status.HTTP_201_CREATED, content=jsonable_encoder(product))
    stock[item_id] = product
    return response
