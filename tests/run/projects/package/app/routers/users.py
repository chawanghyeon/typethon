from ..models import Item


def names(items: list[Item]) -> list[str]:
    return [item.name for item in items]
