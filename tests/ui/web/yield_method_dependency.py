from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI


class Pool:
    def connection(self) -> Iterator[str]:
        yield "conn"


pool = Pool()
app = FastAPI()


@app.get("/")
async def read(conn: Annotated[str, Depends(pool.connection)]) -> dict[str, str]:
    return {"conn": conn}
