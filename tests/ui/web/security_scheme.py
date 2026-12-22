from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.security import OAuth2PasswordBearer

scheme = OAuth2PasswordBearer(tokenUrl="token")
app = FastAPI()


@app.get("/")
async def read(token: Annotated[str, Depends(scheme)]) -> dict[str, str]:
    return {"token": token}
