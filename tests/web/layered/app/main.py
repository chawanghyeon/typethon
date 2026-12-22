from fastapi import FastAPI

from app.config import settings

from .routers import items

app = FastAPI(title=settings.title)

app.include_router(items.router)


@app.get("/")
async def root() -> dict[str, str]:
    return {"title": settings.title}
