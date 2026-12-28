from fastapi import APIRouter, FastAPI

app = FastAPI()
shop = APIRouter(prefix="/shop")
parts = APIRouter(prefix="/parts")


@parts.get("/all")
async def all_parts() -> list[str]:
    return ["nut"]


shop.include_router(parts)
parts.include_router(shop)
shop.include_router(shop)
app.include_router(shop)
