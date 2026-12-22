from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBasic, HTTPBasicCredentials, HTTPBearer

app = FastAPI()


class ApiKeyTeapot(APIKeyHeader):
    def make_not_authenticated_error(self) -> HTTPException:
        return HTTPException(status_code=418, detail="No key", headers={"X-Why": "teapot"})


class BasicForbidden(HTTPBasic):
    def make_not_authenticated_error(self) -> HTTPException:
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed")


class BearerForbidden(HTTPBearer):
    pass


bearer = BearerForbidden(auto_error=False)


@app.get("/key")
def read_key(key: Annotated[str, Depends(ApiKeyTeapot(name="x-key"))]) -> dict[str, str]:
    return {"key": key}


@app.get("/basic")
def read_basic(credentials: Annotated[HTTPBasicCredentials, Depends(BasicForbidden())]) -> dict[str, str]:
    return {"user": credentials.username}


@app.get("/bearer")
def read_bearer(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> dict[str, str]:
    return {"token": credentials.credentials if credentials is not None else "none"}
