__all__ = ["LIMIT", "TABLE", "area"]

LIMIT = 3
TABLE = {"a": 1}


def area(width: int) -> int:
    return width * LIMIT * len(TABLE)
