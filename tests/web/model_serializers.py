from fastapi import FastAPI
from pydantic import BaseModel, field_serializer, model_serializer

app = FastAPI()


class Money(BaseModel):
    label: str
    amount: float
    tags: list[str] = []
    note: str | None = None

    @field_serializer("amount")
    def text(self, value: float) -> str:
        return f"{value:.2f}"

    @field_serializer("tags", when_used="json")
    def joined(self, value: list[str]) -> str:
        return ",".join(value)


class Summary(BaseModel):
    first: int
    rest: list[int]

    @model_serializer
    def flat(self) -> dict[str, int]:
        return {"first": self.first, "total": self.first + sum(self.rest)}


class Report(BaseModel):
    title: str
    money: Money
    summaries: list[Summary] = []


@app.post("/money")
async def make(money: Money) -> Money:
    return money


@app.get("/money/{label}", response_model=Money, response_model_exclude_none=True)
async def read(label: str) -> Money:
    return Money(label=label, amount=2.0, tags=[label, "x"])


@app.get("/money-list")
async def listing() -> list[Money]:
    return [Money(label="a", amount=1.0), Money(label="b", amount=0.5, tags=["t"], note="n")]


@app.post("/summary")
async def total(summary: Summary) -> Summary:
    return summary


@app.post("/report")
async def make_report(body: Report) -> Report:
    return body
