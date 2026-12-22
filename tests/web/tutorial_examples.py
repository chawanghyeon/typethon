from typing import Annotated

from fastapi import Body, FastAPI, Path, Query
from pydantic import BaseModel, Field

app = FastAPI()


class Item(BaseModel):
    name: str
    description: str | None = None
    price: float
    tax: float | None = None

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "name": "Foo",
                    "description": "A very nice Item",
                    "price": 35.4,
                    "tax": 3.2,
                }
            ]
        }
    }


class Product(BaseModel):
    name: str = Field(examples=["Foo"])
    description: str | None = Field(default=None, examples=["A very nice Item"])
    price: float = Field(examples=[35.4])
    tax: float | None = Field(default=None, examples=[3.2])


@app.put("/model-config/{item_id}")
async def update_model_config(item_id: int, item: Item):
    return {"item_id": item_id, "item": item}


@app.put("/field-examples/{item_id}")
async def update_field_examples(item_id: int, product: Product):
    return {"item_id": item_id, "product": product}


@app.put("/body-examples/{item_id}")
async def update_body_examples(
    item_id: int,
    item: Annotated[
        Item,
        Body(
            examples=[
                {
                    "name": "Foo",
                    "description": "A very nice Item",
                    "price": 35.4,
                    "tax": 3.2,
                }
            ],
        ),
    ],
):
    return {"item_id": item_id, "item": item}


@app.put("/openapi-examples/{item_id}")
async def update_openapi_examples(
    item_id: int,
    item: Annotated[
        Item,
        Body(
            openapi_examples={
                "normal": {
                    "summary": "A normal example",
                    "description": "A **normal** item works correctly.",
                    "value": {
                        "name": "Foo",
                        "description": "A very nice Item",
                        "price": 35.4,
                        "tax": 3.2,
                    },
                },
                "converted": {
                    "summary": "An example with converted data",
                    "description": "FastAPI can convert price `strings` to actual `numbers` automatically",
                    "value": {
                        "name": "Bar",
                        "price": "35.4",
                    },
                },
                "invalid": {
                    "summary": "Invalid data is rejected with an error",
                    "value": {
                        "name": "Baz",
                        "price": "thirty five point four",
                    },
                },
            },
        ),
    ],
):
    return {"item_id": item_id, "item": item}


@app.get("/param-examples/{code}")
async def read_param_examples(
    code: Annotated[str, Path(examples=["abc", "def"])],
    q: Annotated[
        str | None,
        Query(
            openapi_examples={
                "short": {"summary": "A short query", "value": "ab"},
                "long": {"summary": "A long query", "value": "abcdefgh"},
            },
        ),
    ] = None,
    n: Annotated[int, Query(examples=[1, 2])] = 1,
):
    return {"code": code, "q": q, "n": n}


@app.put("/old-examples/{item_id}")
async def update_old_examples(
    item_id: int,
    item: Item = Body(
        examples=[{"name": "Foo", "price": 1.5}],
    ),
):
    return {"item_id": item_id, "item": item}
