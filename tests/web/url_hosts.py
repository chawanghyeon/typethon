from fastapi import FastAPI, Request
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

app = FastAPI()
secure = FastAPI()
secure.add_middleware(HTTPSRedirectMiddleware)
trusted = FastAPI()
trusted.add_middleware(TrustedHostMiddleware, allowed_hosts=["good.example", "[::1]"])


@app.get("/here/")
async def here(request: Request) -> dict[str, str]:
    return {"url": str(request.url), "base": str(request.base_url), "route": str(request.url_for("here"))}


@secure.get("/x")
async def moved() -> dict[str, str]:
    return {"x": "y"}


@trusted.get("/x")
async def kept() -> dict[str, str]:
    return {"x": "y"}


app.mount("/secure", secure)
app.mount("/trusted", trusted)
