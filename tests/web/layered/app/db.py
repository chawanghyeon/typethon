from app.models import Item, Stored
from typethon import own

items: dict[int, Stored] = {}
counter: list[int] = [0]


def add(item: own[Item]) -> Stored:
    global counter
    global items
    counter[0] += 1
    stored = Stored(id=counter[0], item=item)
    key = stored.id
    items[key] = stored
    stored = items[key]
    return stored


def find(item_id: int) -> Stored | None:
    return items.get(item_id)
