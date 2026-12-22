from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.security import OpenIdConnect

scheme = OpenIdConnect(openIdConnectUrl="https://example.com/.well-known/openid-configuration")
app = FastAPI()


@app.get("/")
async def read(token: Annotated[str, Depends(scheme)]) -> dict[str, str]:
    return {"token": token}
