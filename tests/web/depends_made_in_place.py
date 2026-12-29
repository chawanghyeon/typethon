from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException

app = FastAPI()


def rank(x_rank: Annotated[int, Header()] = 0) -> int:
    return x_rank


class Base:
    def __init__(self, least: int, name: str = "user") -> None:
        self.least: int = least
        self.name: str = name

    def __call__(self, given: Annotated[int, Depends(rank)]) -> str:
        if given < self.least:
            raise HTTPException(status_code=403, detail=f"{self.name} needs {self.least}")
        return f"{self.name}:{given}"


class AtLeast(Base):
    pass


Editor = Annotated[str, Depends(AtLeast(1, name="editor"))]


@app.get("/edit")
def edit(who: Editor, chief: Annotated[str, Depends(AtLeast(least=0))]) -> dict[str, str]:
    return {"who": who, "chief": chief}


@app.get("/publish", dependencies=[Depends(AtLeast(3, "chief"))])
def publish(who: str = Depends(dependency=Base(2, "writer"))) -> str:
    return who
