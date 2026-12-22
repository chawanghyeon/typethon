from fastapi import FastAPI, Request

app = FastAPI()
versioned = FastAPI(
    title="Versioned",
    servers=[
        {"url": "/v1", "description": "here"},
        {"url": "https://example.com", "description": "Prod"},
    ],
)
plain = FastAPI(title="Plain", root_path_in_servers=False)
closed = FastAPI(title="Closed", openapi_url=None)


@app.get("/")
async def root() -> dict[str, str]:
    return {"app": "main"}


@versioned.get("/ping", summary="Ping")
async def ping(request: Request) -> dict[str, str]:
    return {"root_path": request.scope["root_path"]}


@plain.get("/ping")
async def plain_ping(request: Request) -> dict[str, str]:
    return {"root_path": request.scope["root_path"]}


@closed.get("/ping")
async def closed_ping(request: Request) -> dict[str, str]:
    return {"root_path": request.scope["root_path"]}


app.mount("/v1", versioned)
app.mount("/v2", versioned)
app.mount("/raw/", plain)
app.mount("/closed", closed)
