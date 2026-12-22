from decimal import Decimal

from pydantic import BaseModel, Field


class Count(BaseModel):
    count: int = Field(max_digits=3)


class Money(BaseModel):
    amount: Decimal = Field(max_digits=4)
    note: str = Field(decimal_places=2)
