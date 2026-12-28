from dataclasses import dataclass

from fastapi import FastAPI

app = FastAPI()


@dataclass
class Item:
    name: str
    price: float


@dataclass
class Sale(Item):
    discount: float = 0.5
    tags: list[str] | None = None


@app.post("/sales")
async def sell(sale: Sale) -> Sale:
    return Sale(sale.name.upper(), sale.price * sale.discount, sale.discount, sale.tags)


@app.get("/items")
async def items() -> list[Item]:
    return [Item("pear", 1.5)]
