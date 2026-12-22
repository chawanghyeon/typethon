from dataclasses import dataclass, field

from fastapi import FastAPI


@dataclass
class Item:
    name: str
    price: float
    tags: list[str] = field(default_factory=list)
    description: str | None = None
    tax: float | None = None


@dataclass
class Author:
    name: str
    items: list[Item] = field(default_factory=list)


@dataclass(frozen=True)
class Audit:
    count: int
    note: str


app = FastAPI()


def audit_text(count: int) -> str:
    entry = Audit(count, "seen")
    return f"{entry.note} {entry.count} {entry == Audit(count, 'seen')}"


@app.get("/items/next", response_model=Item)
async def read_next_item():
    return {
        "name": "Island In The Moon",
        "price": 12.99,
        "description": "A place to be playin' and havin' fun",
        "tags": ["breater"],
    }


@app.post("/authors/{author_id}/items/", response_model=Author)
async def create_author_items(author_id: str, items: list[Item]):
    return {"name": author_id, "items": items}


@app.get("/authors/", response_model=list[Author])
def get_authors():
    return [
        {"name": "Breaters", "items": [{"name": "Island", "price": 1.5}, {"name": "Holy", "price": 2.0}]},
        {"name": "Empty", "items": []},
    ]


@app.get("/audit/{count}")
def audit(count: int) -> str:
    return audit_text(count)
