from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.security import HTTPAuthorizationCredentials, OpenIdConnect
from fastapi.security.http import HTTPBase

app = FastAPI()
connect = OpenIdConnect(openIdConnectUrl="https://example.com/.well-known/openid-configuration")
optional_connect = OpenIdConnect(
    openIdConnectUrl="https://example.com/other", scheme_name="Optional", description="Maybe", auto_error=False
)
custom = HTTPBase(scheme="hoba", description="A custom scheme")
quiet = HTTPBase(scheme="negotiate", scheme_name="Quiet", auto_error=False)


@app.get("/connect")
async def read_connect(token: Annotated[str, Depends(connect)]) -> str:
    return token


@app.get("/optional")
async def read_optional(token: Annotated[str | None, Depends(optional_connect)]) -> str:
    return token or "none"


@app.get("/custom")
async def read_custom(creds: Annotated[HTTPAuthorizationCredentials, Depends(custom)]) -> str:
    return creds.scheme + "/" + creds.credentials


@app.get("/quiet")
async def read_quiet(creds: Annotated[HTTPAuthorizationCredentials | None, Depends(quiet)]) -> str:
    if creds is None:
        return "none"
    return creds.credentials
