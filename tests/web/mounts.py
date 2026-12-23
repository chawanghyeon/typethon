from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse

app = FastAPI(title="Main API")
sub = FastAPI(title="Sub API", version="2.0.0", docs_url="/help", redoc_url=None)
inner = FastAPI(title="Inner API", openapi_url="/schema.json", docs_url=None)
tenants = FastAPI(title="Tenant API", description="One per tenant")
items = APIRouter(prefix="/items", tags=["items"])


class Gone(Exception):
    def __init__(self, name: str) -> None:
        self.name: str = name


async def need_key(key: str) -> str:
    if key != "open":
        raise HTTPException(status_code=403, detail="bad key")
    return key


@app.exception_handler(Gone)
async def main_gone(request: Request, exc: Gone) -> PlainTextResponse:
    return PlainTextResponse(f"main: {exc.name}", status_code=418)


@sub.exception_handler(Gone)
async def sub_gone(request: Request, exc: Gone) -> PlainTextResponse:
    return PlainTextResponse(f"sub: {exc.name}", status_code=410)


@app.get("/")
async def root(request: Request) -> dict[str, str]:
    return {
        "app": "main",
        "root_path": request.scope["root_path"],
        "url": str(request.url),
        "base": str(request.base_url),
    }


@app.get("/sub/early")
async def early() -> dict[str, str]:
    return {"app": "main", "route": "early"}


app.mount("/sub", sub)


@app.get("/sub/late")
async def late() -> dict[str, str]:
    return {"app": "main", "route": "late"}


@app.get("/gone/{name}")
async def main_gone_route(name: str) -> dict[str, str]:
    if name != "":
        raise Gone(name)
    return {"name": name}


@sub.get("/")
async def sub_root(request: Request) -> dict[str, str]:
    return {
        "app": "sub",
        "root_path": request.scope["root_path"],
        "path": request.url.path,
        "url": str(request.url),
        "base": str(request.base_url),
    }


@sub.get("/guarded")
async def guarded(key: Annotated[str, Depends(need_key)]) -> dict[str, str]:
    return {"key": key}


@sub.get("/gone/{name}")
async def sub_gone_route(name: str) -> dict[str, str]:
    if name != "":
        raise Gone(name)
    return {"name": name}


@items.get("/{item_id}")
async def read_item(item_id: int) -> dict[str, int]:
    return {"item_id": item_id}


@items.post("/")
async def make_item() -> dict[str, str]:
    return {"made": "yes"}


sub.include_router(items)
sub.mount("/inner", inner)


@sub.get("/inner/shadow")
async def shadowed() -> dict[str, str]:
    return {"app": "sub", "route": "shadowed"}


@inner.get("/")
async def inner_root(request: Request) -> dict[str, str]:
    return {"app": "inner", "root_path": request.scope["root_path"], "path": request.url.path}


@inner.get("/echo/{word}")
async def echo(word: str, request: Request) -> dict[str, str]:
    return {"word": word, "root_path": request.scope["root_path"]}


app.mount("/tenants/{tenant}", tenants)


@tenants.get("/")
async def tenant_root(request: Request) -> dict[str, str]:
    return {"tenant": request.path_params["tenant"], "root_path": request.scope["root_path"]}


@tenants.get("/orders/{order}")
async def tenant_order(order: str, request: Request) -> dict[str, str]:
    return {
        "tenant": request.path_params["tenant"],
        "order": order,
        "count": str(len(request.path_params)),
    }
