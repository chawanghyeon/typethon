from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

app = FastAPI()
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["example.*"])


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}
