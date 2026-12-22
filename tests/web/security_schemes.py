from typing import Annotated

from fastapi import Depends, FastAPI, Security
from fastapi.security import (
    APIKeyCookie,
    APIKeyHeader,
    APIKeyQuery,
    HTTPAuthorizationCredentials,
    HTTPBasic,
    HTTPBasicCredentials,
    HTTPBearer,
    HTTPDigest,
    OAuth2PasswordBearer,
    OAuth2PasswordRequestForm,
    SecurityScopes,
)

app = FastAPI()
oauth2 = OAuth2PasswordBearer(tokenUrl="token", scopes={"read": "Read items", "write": "Write items"})
optional_oauth2 = OAuth2PasswordBearer(tokenUrl="token", scheme_name="Optional", auto_error=False)
bearer = HTTPBearer(bearerFormat="JWT", description="A token")
digest = HTTPDigest(auto_error=False)
basic = HTTPBasic(realm="shop")
key = APIKeyHeader(name="X-Api-Key")
query_key = APIKeyQuery(name="api_key", auto_error=False)
cookie_key = APIKeyCookie(name="session", scheme_name="Session")


def current(scopes: SecurityScopes, token: Annotated[str, Depends(oauth2)]) -> str:
    return scopes.scope_str + ":" + token


def outer(scopes: SecurityScopes, value: Annotated[str, Security(current, scopes=["write"])]) -> str:
    return "outer[" + scopes.scope_str + "]" + value


@app.post("/token")
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()]) -> dict[str, str]:
    return {
        "user": form.username,
        "scopes": ",".join(form.scopes),
        "grant": form.grant_type or "none",
        "client": form.client_id or "none",
    }


@app.get("/read")
async def read(user: Annotated[str, Security(current, scopes=["read"])]) -> str:
    return user


@app.get("/both")
async def both(user: Annotated[str, Security(current, scopes=["read", "write"])]) -> str:
    return user


@app.get("/chain")
async def chain(user: Annotated[str, Security(outer, scopes=["read"])]) -> str:
    return user


@app.get("/optional")
async def optional(token: Annotated[str | None, Depends(optional_oauth2)]) -> str:
    return token or "none"


@app.get("/bearer")
async def only_bearer(creds: Annotated[HTTPAuthorizationCredentials, Depends(bearer)]) -> str:
    return creds.scheme + "/" + creds.credentials


@app.get("/digest")
async def only_digest(creds: Annotated[HTTPAuthorizationCredentials | None, Depends(digest)]) -> str:
    if creds is None:
        return "none"
    return creds.credentials


@app.get("/basic")
async def only_basic(creds: Annotated[HTTPBasicCredentials, Depends(basic)]) -> str:
    return creds.username + "/" + creds.password


@app.get("/key")
async def only_key(value: Annotated[str, Depends(key)]) -> str:
    return value


@app.get("/query-key")
async def only_query_key(value: Annotated[str | None, Depends(query_key)]) -> str:
    return value or "none"


@app.get("/cookie-key", dependencies=[Depends(cookie_key)])
async def only_cookie_key() -> str:
    return "granted"
