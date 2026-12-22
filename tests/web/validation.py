from typing import Annotated

from fastapi import FastAPI, Path, Query
from pydantic import BaseModel, Field

app = FastAPI()


class Product(BaseModel):
    name: str = Field(min_length=2, max_length=8)
    sku: str = Field(pattern=r"^[A-Z]{3}-\d{3}$")
    price: float = Field(gt=0, le=1000)
    quantity: int = Field(default=1, ge=0, le=99)
    tags: list[str] = Field(default=[], max_length=3)
    ratio: float = Field(default=1.0, multiple_of=0.25)
    note: str | None = Field(default=None, max_length=5, alias="remark")


@app.post("/products")
async def create_product(product: Product) -> Product:
    return product


@app.get("/products/{product_id}")
async def read_product(
    product_id: Annotated[int, Path(title="The ID", ge=1, le=1000)],
    q: Annotated[str, Query(min_length=2)] = "ab",
    size: Annotated[int, Query(gt=0, lt=10)] = 1,
) -> dict[str, str]:
    return {"product_id": str(product_id), "q": q, "size": str(size)}


@app.get("/codes/{code}")
async def read_code(code: Annotated[str, Path(pattern="^[a-z]{2}[0-9]$", max_length=3)]) -> dict[str, str]:
    return {"code": code}


@app.get("/many")
async def many(a: int, b: float, c: bool, d: str, e: list[int] = Query()) -> dict[str, str]:
    return {"a": str(a), "b": str(b), "c": str(c), "d": d, "e": str(e)}
