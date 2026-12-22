from app import models


def count(items: list[models.Item]) -> int:
    return len(items)
