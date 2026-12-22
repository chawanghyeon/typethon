from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute

app = FastAPI()
router = APIRouter(route_class=APIRoute)


@router.get("/")
async def root() -> dict[str, str]:
    return {"hello": "world"}


app.include_router(router)
