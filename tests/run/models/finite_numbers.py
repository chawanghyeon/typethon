from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, FiniteFloat, ValidationError


class Reading(BaseModel):
    x: float = Field(ge=0, allow_inf_nan=False)
    y: float | None = Field(default=None, allow_inf_nan=False)
    z: FiniteFloat = 1.0
    n: Annotated[int, Field(allow_inf_nan=False, gt=0)] = 1
    d: Decimal = Field(default=Decimal(1), allow_inf_nan=False)
    w: float = Field(default=2.0, allow_inf_nan=True, le=5)


def main() -> None:
    inf = float("inf")
    for x, y in [(1.0, None), (inf, None), (-inf, 1.0), (-1.0, inf), (float("nan"), 2.0)]:
        try:
            print(Reading(x=x, y=y))
        except ValidationError as e:
            print(e)
            print(e.errors(include_url=False))
    for text in ['{"x": Infinity}', '{"x": 1e999}', '{"x": "nan", "z": NaN}', '{"x": 0, "n": 0, "w": NaN}', '{"x": 2}']:
        try:
            print(Reading.model_validate_json(text))
        except ValidationError as e:
            print(e)
    try:
        Reading(x=1.0, z=inf)
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
