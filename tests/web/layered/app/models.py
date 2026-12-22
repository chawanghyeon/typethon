from pydantic import BaseModel


class Item(BaseModel):
    name: str
    price: float
    qty: int = 1


class Stored(BaseModel):
    id: int
    item: Item
