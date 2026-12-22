from pydantic import BaseModel, field_serializer, model_serializer


class Price(BaseModel):
    name: str
    amount: float
    tags: list[str] = []
    note: str | None = None

    @field_serializer("amount")
    def money(self, value: float) -> str:
        return f"{value:.2f}"

    @field_serializer("tags")
    def joined(self, value: list[str]) -> str:
        return ",".join(value)


class Cents(Price):
    @field_serializer("amount")
    def money(self, value: float) -> str:
        return str(round(value * 100))


class Child(Price):
    extra: int = 0


class Stamp(BaseModel):
    label: str
    count: int

    @field_serializer("label", when_used="json")
    def shout(self, value: str) -> str:
        return value.upper()

    @field_serializer("count", when_used="always")
    def doubled(self, value: int) -> int:
        return value * 2


class Both(BaseModel):
    a: int
    b: int

    @field_serializer("a", "b")
    def negated(self, value: int) -> int:
        return -value


class Total(BaseModel):
    first: int
    rest: list[int]

    @model_serializer
    def flat(self) -> dict[str, int]:
        return {"first": self.first, "total": self.first + sum(self.rest)}


class Wrapper(BaseModel):
    stamps: list[Stamp]
    total: Total
    price: Price | None = None


def main() -> None:
    p = Price(name="pen", amount=1.5, tags=["a", "b"])
    print(p.model_dump_json())
    print(p.model_dump())
    print(p.model_dump(mode="json"))
    print(repr(p), p.amount, p.tags)
    q = Price(name="x", amount=2.0)
    print(q.model_dump_json(exclude_none=True))
    print(q.model_dump_json(exclude_defaults=True))
    print(Cents(name="n", amount=1.25).model_dump_json())
    print(Child(name="c", amount=3.0, extra=4).model_dump_json())
    s = Stamp(label="ab", count=3)
    print(s.model_dump_json())
    print(s.model_dump())
    print(s.model_dump(mode="json"))
    print(Both(a=1, b=-2).model_dump_json())
    t = Total(first=1, rest=[2, 3])
    print(t.model_dump_json(), t.model_dump(), t)
    w = Wrapper(stamps=[s, Stamp(label="z", count=0)], total=t, price=p)
    print(w.model_dump_json())
    print(w.model_dump())
    print(w.model_dump(mode="json"))
    loaded = Stamp.model_validate_json('{"label": "q", "count": 5}')
    print(repr(loaded), loaded.model_dump_json())


if __name__ == "__main__":
    main()
