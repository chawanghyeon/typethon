from fastapi import APIRouter, FastAPI

app = FastAPI()
router = APIRouter()
bare = APIRouter()


@router.get("/items")
async def items() -> dict[str, str]:
    return {"items": "none"}


@bare.get("")
async def nothing() -> dict[str, str]:
    return {"path": "none"}


app.include_router(router, prefix="v1")
app.include_router(router, prefix="/v2/")
app.include_router(bare)
app.include_router(bare, prefix="/bare")
