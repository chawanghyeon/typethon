from typing import Annotated

from fastapi import FastAPI, Query

app = FastAPI(
    contact={"email": "me@Example.com", "url": "https://Example.com", "name": "Me"},
    license_info={"url": "https://example.com:443/a/../b c", "name": "MIT"},
    openapi_external_docs={"url": "https://example.com"},
    openapi_tags=[{"name": "items", "externalDocs": {"url": "https://example.com?q=1", "description": "More"}}],
    servers=[
        {
            "url": "https://{env}.example.com",
            "variables": {"env": {"description": "Where", "default": "a", "enum": ["a"]}},
        }
    ],
)


@app.webhooks.get("ping")
def ping(token: str, limit: Annotated[int, Query(ge=1)] = 1) -> None:
    pass


@app.get("/", tags=["items"])
async def root() -> str:
    return "ok"


@app.get("/linked", openapi_extra={"externalDocs": {"url": "https://example.com"}})
async def linked() -> str:
    return "ok"
