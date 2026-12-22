from pydantic import BaseModel, field_serializer


class Price(BaseModel):
    amount: float

    @field_serializer("amount")
    def money(self, value: float) -> str:
        return f"{value:.2f}"


class Cents(Price):
    @field_serializer("amount")
    def cents(self, value: float) -> int:
        return round(value * 100)


def main() -> None:
    print(Cents(amount=1.5).model_dump_json())


if __name__ == "__main__":
    main()
