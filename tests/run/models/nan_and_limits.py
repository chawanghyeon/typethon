from pydantic import BaseModel, Field, ValidationError


class Open(BaseModel):
    low: float = Field(default=1.0, gt=0)
    high: float | None = Field(default=1.0, lt=10)


class Closed(BaseModel):
    low: float = Field(default=1.0, ge=0)
    high: float = Field(default=1.0, le=10)


def build(low: float, high: float) -> str:
    try:
        return repr(Open(low=low, high=high)) + " " + repr(Closed(low=low, high=high))
    except ValidationError as e:
        return str(e)


def closed(low: float, high: float) -> str:
    try:
        return repr(Closed(low=low, high=high))
    except ValidationError as e:
        return str(e)


def main() -> None:
    nan, inf = float("nan"), float("inf")
    print(build(nan, nan))
    print(build(nan, 1.0))
    print(closed(nan, nan))
    print(build(inf, -inf))
    print(build(-inf, inf))
    print(build(0.0, 10.0))
    print(build(0.5, 9.5))
    try:
        print(Open.model_validate_json('{"low": NaN, "high": NaN}'))
    except ValidationError as e:
        print(e)
    try:
        print(Closed.model_validate_json('{"low": NaN, "high": NaN}'))
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
