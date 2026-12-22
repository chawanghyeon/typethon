from decimal import Decimal
from uuid import NAMESPACE_DNS, UUID, uuid5

from pydantic import BaseModel, Field, ValidationError


class Price(BaseModel):
    amount: Decimal = Field(max_digits=5, decimal_places=2, ge=0)
    code: UUID
    tip: Decimal = Field(default=Decimal("0.50"), lt=10, multiple_of=0.25)
    others: list[UUID] = []
    extra: Decimal | None = None


def read(text: str) -> str:
    try:
        return repr(Price.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def make(amount: Decimal, code: UUID, tip: Decimal) -> str:
    try:
        return repr(Price(amount=amount, code=code, tip=tip))
    except ValidationError as e:
        return str(e)


def main() -> None:
    code = "12345678-1234-5678-1234-567812345678"
    print(read('{"amount": "12.5", "code": "' + code + '"}'))
    print(read('{"amount": 3, "code": "12345678123456781234567812345678", "tip": 1.5}'))
    print(read('{"amount": 1.25, "code": "' + code + '", "others": ["' + code + '"], "extra": "7"}'))
    print(read('{"amount": "abc", "code": "nope"}'))
    print(read('{"amount": [], "code": 5}'))
    print(read('{"amount": "NaN", "code": "' + code + '"}'))
    print(read('{"amount": "123456", "code": "' + code + '"}'))
    print(read('{"amount": "1.234", "code": "' + code + '"}'))
    print(read('{"amount": "1234.5", "code": "' + code + '"}'))
    print(read('{"amount": "-1", "code": "' + code + '"}'))
    print(read('{"amount": "1", "code": "' + code + '", "tip": "10"}'))
    print(read('{"amount": "1", "code": "' + code + '", "tip": "0.3"}'))
    print(read('{"amount": "1", "code": "12345678-1234-5678-1234-56781234567"}'))
    print(read('{"amount": "1", "code": "12345678-1234-5678-1234"}'))
    print(read('{"amount": "1", "code": "urn:uuid:' + code.upper() + '"}'))
    print(read('{"amount": "1", "code": "{' + code + '}"}'))
    p = Price(amount=Decimal("12.50"), code=uuid5(NAMESPACE_DNS, "example.com"), tip=Decimal(2))
    print(p)
    print(p.model_dump_json())
    print(make(Decimal(123456), UUID(code), Decimal(1)))
    print(make(Decimal("1.234"), UUID(code), Decimal(1)))
    print(make(Decimal("1234.5"), UUID(code), Decimal(1)))
    print(make(Decimal(-1), UUID(code), Decimal(10)))
    print(make(Decimal(1), UUID(code), Decimal("0.3")))


if __name__ == "__main__":
    main()
