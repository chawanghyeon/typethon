from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.security import OAuth2

scheme = OAuth2(flows={"password": {"tokenUrl": "token"}})
app = FastAPI()


@app.get("/")
async def read(token: Annotated[str, Depends(scheme)]) -> dict[str, str]:
    return {"token": token}
