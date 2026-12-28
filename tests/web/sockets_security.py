from typing import Annotated

from fastapi import Depends, FastAPI, Security, WebSocket
from fastapi.security import APIKeyCookie, APIKeyHeader, APIKeyQuery, OAuth2PasswordBearer, SecurityScopes

app = FastAPI()
in_header = APIKeyHeader(name="X-Key")
in_query = APIKeyQuery(name="key", auto_error=False)
in_cookie = APIKeyCookie(name="session", auto_error=False)
token_of = OAuth2PasswordBearer(tokenUrl="token", scopes={"read": "Read", "write": "Write"}, auto_error=False)


def reader(scopes: SecurityScopes, token: Annotated[str | None, Depends(token_of)]) -> str:
    return f"{token} for {scopes.scope_str}"


@app.websocket("/header")
async def by_header(websocket: WebSocket, key: Annotated[str, Depends(in_header)]) -> None:
    await websocket.accept()
    await websocket.send_text(f"header {key}")
    await websocket.close()


@app.websocket("/either")
async def by_either(
    websocket: WebSocket,
    query: Annotated[str | None, Depends(in_query)],
    cookie: Annotated[str | None, Depends(in_cookie)],
) -> None:
    if query is None and cookie is None:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    await websocket.send_text(f"query {query} cookie {cookie}")
    await websocket.close()


@app.websocket("/token", dependencies=[Depends(in_query)])
async def by_token(websocket: WebSocket, who: Annotated[str, Security(reader, scopes=["read", "write"])]) -> None:
    await websocket.accept()
    await websocket.send_text(who)
    await websocket.close()
