from pydantic import BaseModel, ValidationError, field_validator, model_validator


class Range(BaseModel):
    low: int
    high: int
    label: str

    @field_validator("label")
    @classmethod
    def clean(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("low", "high")
    @classmethod
    def positive(cls, v: int) -> int:
        if v < 0:
            raise ValueError("must not be negative")
        return v

    @model_validator(mode="after")
    def ordered(self) -> "Range":
        if self.low > self.high:
            raise ValueError("low is above high")
        return self


def build(low: int, high: int) -> str:
    try:
        return repr(Range(low=low, high=high, label="  Mixed "))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(build(1, 5))
    print(build(-1, 5))
    print(build(7, 5))


if __name__ == "__main__":
    main()
