from decimal import Decimal
from uuid import UUID

from typethon import inout


def double(x: inout[Decimal]) -> None:
    x *= 2


def ident(u: UUID) -> int:
    return 1
