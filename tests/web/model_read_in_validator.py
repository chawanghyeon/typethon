from fastapi import FastAPI
from pydantic import BaseModel, Field, field_validator

app = FastAPI()


class Point(BaseModel):
    x: int = Field(le=9)
    label: str = "p"

    @field_validator("label")
    @classmethod
    def short(cls, value: str) -> str:
        if len(value) > 3:
            raise ValueError("at most 3 letters")
        return value


class Shape(BaseModel):
    name: str
    corner: str

    @field_validator("corner")
    @classmethod
    def reads(cls, value: str) -> str:
        return str(Point.model_validate_json(value).x)


@app.post("/shapes")
def add(shape: Shape) -> Shape:
    return shape


@app.post("/rows")
def add_all(shapes: list[Shape]) -> int:
    return len(shapes)
