from fastapi import FastAPI
from pydantic import BaseModel, Field, computed_field

app = FastAPI()


class Box(BaseModel):
    width: int
    height: int
    label: str = Field(default="box", serialization_alias="boxLabel")

    @computed_field
    @property
    def area(self) -> int:
        return self.width * self.height

    @computed_field(alias="shortText", description="width by height")
    @property
    def text(self) -> str:
        return f"{self.width}x{self.height}"


@app.post("/boxes", response_model=Box)
async def make(box: Box) -> Box:
    return box


@app.get("/box")
async def one() -> Box:
    return Box(width=2, height=5)
