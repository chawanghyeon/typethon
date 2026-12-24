import asyncio
import copy
import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Self
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from typethon import borrow, inout

logger = logging.getLogger(__name__)


class ItemBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=50, examples=["Hammer"])
    price: float = Field(gt=0)
    tags: list[str] = Field(default_factory=list)

    @field_validator("tags")
    @classmethod
    def lower(cls, v: list[str]) -> list[str]:
        return [t.lower() for t in v]


class Item(ItemBase):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Page(BaseModel):
    items: list[Item]
    total: int
    limit: int
    offset: int


class Repo:
    def __init__(self) -> None:
        self._items: dict[UUID, Item] = {}

    async def add(self: inout[Self], data: ItemBase) -> borrow[Item]:
        item = Item(**data.model_dump())
        key = item.id
        self._items[key] = item
        item = self._items[key]
        return item

    async def get(self, item_id: UUID) -> borrow[Item | None]:
        return self._items.get(item_id)

    async def list(self, q: str | None, limit: int, offset: int) -> tuple[list[Item], int]:
        found = [i for i in self._items.values() if q is None or q.lower() in i.name.lower()]
        found.sort(key=lambda i: i.created_at)
        return copy.deepcopy(found[offset : offset + limit]), len(found)

    async def delete(self: inout[Self], item_id: UUID) -> bool:
        return self._items.pop(item_id, None) is not None


repo = Repo()


def get_repo() -> borrow[Repo]:
    global repo
    return repo


RepoDep = Annotated[Repo, Depends(get_repo)]


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("starting")
    yield
    logger.info("stopping")


app = FastAPI(title="Shop", lifespan=lifespan)
router = APIRouter(prefix="/items", tags=["items"])


def audit(message: str) -> None:
    logger.info("audit %s", message)


@router.post("", response_model=Item, status_code=status.HTTP_201_CREATED)
async def create(data: ItemBase, repo: inout[RepoDep], tasks: BackgroundTasks):
    item = await repo.add(data)
    tasks.add_task(audit, f"created {item.name}")
    return item


@router.get("", response_model=Page)
async def index(repo: RepoDep, q: str | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 20, offset: int = 0):
    items, total = await repo.list(q, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/{item_id}")
async def show(item_id: UUID, repo: RepoDep) -> Item:
    item = await repo.get(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Item {item_id} not found")
    return item


@router.delete("/{item_id}", status_code=204)
async def remove(item_id: UUID, repo: inout[RepoDep]) -> None:
    if not await repo.delete(item_id):
        raise HTTPException(404, "nope")


@app.exception_handler(ValueError)
async def value_error(request: Request, exc: ValueError) -> Response:
    return JSONResponse(status_code=400, content={"error": str(exc), "path": request.url.path})


@app.get("/stream")
async def stream():
    async def events():
        for i in range(3):
            yield f"data: {i}\n\n"
            await asyncio.sleep(0)

    return StreamingResponse(events(), media_type="text/event-stream")


@app.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "ttl": timedelta(minutes=5).total_seconds()}


app.include_router(router)
