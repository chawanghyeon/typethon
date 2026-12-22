from enum import StrEnum
from uuid import UUID

from fastapi import FastAPI


class ModelName(StrEnum):
    alexnet = "alexnet"
    resnet = "resnet"
    lenet = "lenet"


app = FastAPI()


@app.get("/")
async def root() -> dict[str, str]:
    return {"message": "Hello World"}


@app.get("/items/{item_id}")
async def read_item(item_id: int) -> dict[str, int]:
    return {"item_id": item_id}


@app.get("/users/me")
async def read_user_me() -> dict[str, str]:
    return {"user_id": "the current user"}


@app.get("/users/{user_id}")
async def read_user(user_id: str) -> dict[str, str]:
    return {"user_id": user_id}


@app.get("/models/{model_name}")
async def get_model(model_name: ModelName) -> dict[str, str]:
    if model_name is ModelName.alexnet:
        return {"model_name": model_name.value, "message": "Deep Learning FTW!"}
    if model_name.value == "lenet":
        return {"model_name": model_name.value, "message": "LeCNN all the images"}
    return {"model_name": model_name.value, "message": "Have some residuals"}


@app.get("/files/{file_path:path}")
async def read_file(file_path: str) -> dict[str, str]:
    return {"file_path": file_path}


@app.get("/floats/{x}")
async def read_float(x: float) -> dict[str, float]:
    return {"x": x}


@app.get("/flags/{flag}")
async def read_flag(flag: bool) -> dict[str, bool]:
    return {"flag": flag}


@app.get("/ids/{uid}")
async def read_id(uid: UUID) -> dict[str, str]:
    return {"uid": str(uid)}


@app.get("/digits/{n:int}")
async def read_digits(n: int) -> dict[str, int]:
    return {"n": n}


@app.get("/versions/v{major}")
async def read_version(major: int) -> dict[str, int]:
    return {"major": major}
