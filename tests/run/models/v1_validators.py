from typing import Any

from pydantic import BaseModel, ValidationError, root_validator, validator


class Country(BaseModel):
    name: str

    @validator("name", pre=True, always=True)
    def name_is_none(cls, v: Any) -> Any:  # noqa: ANN401
        if v is None:
            return "Undefined Country"
        return v


class Network(BaseModel):
    name: str = ""
    country: Country | None = None

    @validator("name", pre=True, always=True)
    def name_is_none(cls, v: Any) -> Any:  # noqa: ANN401
        if v is None or (isinstance(v, str) and v == ""):
            return "Undefined network"
        return v

    @validator("country", pre=True, always=True)
    def country_is_none(cls, v: Any) -> Any:  # noqa: ANN401
        if v is None:
            return {"name": "Undefined Country"}
        return v


def titled(value: str) -> str:
    return value.title()


class Booking(BaseModel):
    guest: str
    first: int
    last: int
    note: str = "none"

    guest_titled = validator("guest", allow_reuse=True)(titled)  # type: ignore

    @validator("last")
    def ordered(cls, v: int, values: dict[str, Any]) -> int:
        if "first" in values and v < values["first"]:
            raise ValueError("last is before first")
        return v

    @validator("note", always=True)
    def filled(cls, v: str, values: dict[str, Any], **kwargs: Any) -> str:  # noqa: ANN401
        return v + " for " + values.get("guest", "nobody")


class Span(BaseModel):
    low: int
    high: int
    label: str = "span"

    @root_validator(pre=True)
    def refuse_empty(cls, values: dict[str, Any]) -> dict[str, Any]:
        if "low" not in values:
            raise ValueError("low is needed")
        return values

    @root_validator(skip_on_failure=True)
    def in_order(cls, values: dict[str, Any]) -> dict[str, Any]:
        if values["low"] > values["high"]:
            raise ValueError("low is above high")
        values["label"] = values["label"].upper()
        return values


def main() -> None:
    print(repr(Network.model_validate_json('{"name": null, "country": null}')))
    print(repr(Network.model_validate_json('{"name": "ABC", "country": {"name": null}}')))
    print(repr(Network.model_validate_json("{}")))
    print(repr(Booking(guest="ann lee", first=1, last=3)))
    for text in ('{"guest": "bo", "first": 5, "last": 2}', '{"guest": "bo", "first": "x", "last": 2}'):
        try:
            print(repr(Booking.model_validate_json(text)))
        except ValidationError as error:
            print(error)
    print(repr(Span(low=1, high=2)))
    for text in ('{"high": 2}', '{"low": 3, "high": 2}', '{"low": "x", "high": 2}'):
        try:
            print(repr(Span.model_validate_json(text)))
        except ValidationError as error:
            print(error)


if __name__ == "__main__":
    main()
