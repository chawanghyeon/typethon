from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, FastAPI, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

app = FastAPI()
router = APIRouter(prefix="/named", default_response_class=JSONResponse)


class Reading(BaseModel):
    at: datetime
    value: float
    price: Decimal


def reading(value: float) -> Reading:
    return Reading(at=datetime(2024, 1, 2, tzinfo=UTC), value=value, price=Decimal("1.50"))


@app.get("/variable")
async def variable():
    data = {"at": datetime(2024, 1, 2, tzinfo=UTC)}
    return data


@app.get("/when")
async def when():
    return datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC)


@app.get("/span")
async def span():
    data = {"span": timedelta(seconds=90)}
    return data


@app.get("/tiny")
async def tiny():
    data = {"tiny": 1e-7, "small": 0.00001}
    return data


@app.get("/days")
async def days():
    return [date(2024, 1, day) for day in range(1, 3)]


@app.get("/unmodeled", response_model=None)
async def unmodeled() -> dict[str, datetime]:
    data = {"at": datetime(2024, 1, 2, tzinfo=UTC)}
    return data


@app.get("/reading")
async def untyped_reading():
    found = reading(1e-7)
    return found


@app.get("/typed")
async def typed() -> dict[str, float]:
    data = {"tiny": 1e-7}
    return data


@app.get("/typed-price")
async def typed_price() -> dict[str, Decimal]:
    return {"price": Decimal("1.50")}


@app.get("/price")
async def price():
    return {"price": Decimal("1.50"), "count": Decimal(3), "many": Decimal("12E+3"), "none": Decimal("-0")}


@app.get("/wide/{price}")
async def wide(price: Decimal):
    return {"price": price}


@app.get("/prices")
async def prices():
    found = [Decimal("0.1"), Decimal(20)]
    return found


@app.get("/content")
async def content() -> JSONResponse:
    return JSONResponse({"tiny": 1e-7})


@app.get("/ratio")
async def ratio(below: Annotated[float, Query()] = 0.0):
    return {"ratio": below, "limit": float("inf") if below == 0.0 else 1.0}


@app.get("/ratios")
async def ratios():
    found = [1.0, float("nan")]
    return found


@app.get("/ratio-content")
async def ratio_content(below: float = 0.0) -> Response:
    return JSONResponse({"ratio": float("-inf") if below == 0.0 else below})


@app.get("/ratio-typed")
async def ratio_typed() -> dict[str, float]:
    data = {"ratio": float("inf")}
    return data


@app.get("/explicit", response_class=JSONResponse)
async def explicit() -> dict[str, float]:
    return {"tiny": 1e-7}


@app.get("/explicit-variable", response_class=JSONResponse)
async def explicit_variable() -> dict[str, float]:
    data = {"tiny": 1e-7}
    return data


@app.get("/explicit-mixed", response_class=JSONResponse)
async def explicit_mixed() -> dict:
    return {"tiny": 1e-7, "name": "mixed", "count": 3}


@router.get("/reading")
async def named_reading() -> Reading:
    return reading(1e-7)


@router.get("/ratio")
async def named_ratio() -> dict[str, float]:
    data = {"ratio": float("inf")}
    return data


app.include_router(router)
