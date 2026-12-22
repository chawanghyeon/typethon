from decimal import Decimal
from uuid import UUID


def double(x: Decimal) -> Decimal:
    return x * 2


def ident(u: UUID) -> int:
    return 1
