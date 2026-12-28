from fastapi import APIRouter, Depends, FastAPI, Response

app = FastAPI()
inner = FastAPI()
shop = APIRouter(prefix="/shop", tags=["shop"])
parts = APIRouter(prefix="/parts")


async def mark(response: Response) -> None:
    response.headers["X-Marked"] = "yes"


@shop.get("/early")
async def early() -> str:
    return "early"


app.include_router(shop, prefix="/v1", dependencies=[Depends(mark)], responses={404: {"description": "none"}})
app.mount("/v1", inner)
shop.include_router(parts)


@shop.get("/late")
async def late() -> str:
    return "late"


@parts.get("/{number}")
async def part(number: int) -> int:
    return number


@inner.get("/shop/late")
async def under() -> str:
    return "under"


@inner.get("/own")
async def own_page() -> str:
    return "own"
