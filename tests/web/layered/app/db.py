from app.models import Item, Stored
from typethon import own

items: dict[int, Stored] = {}
counter: list[int] = [0]


def add(item: own[Item]) -> Stored:
    counter[0] += 1
    stored = Stored(id=counter[0], item=item)
    items[stored.id] = stored
    return stored


def find(item_id: int) -> Stored | None:
    return items.get(item_id)
