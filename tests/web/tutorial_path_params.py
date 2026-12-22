from enum import Enum

from fastapi import FastAPI

app = FastAPI()


class ModelName(str, Enum):  # noqa: UP042
    alexnet = "alexnet"
    resnet = "resnet"
    lenet = "lenet"


class Size(int, Enum):
    small = 1
    large = 2


@app.get("/items/{item_id}")
async def read_item(item_id: int):
    return {"item_id": item_id}


@app.get("/floats/{value}")
async def read_float(value: float):
    return {"value": value}


@app.get("/flags/{flag}")
async def read_flag(flag: bool):
    return {"flag": flag}


@app.get("/users/me")
async def read_user_me():
    return {"user_id": "the current user"}


@app.get("/users/{user_id}")
async def read_user(user_id: str):
    return {"user_id": user_id}


@app.get("/users")
async def read_users():
    return ["Rick", "Morty"]


@app.get("/users")
async def read_users2():
    return ["Bean", "Elfo"]


@app.get("/models/{model_name}")
async def get_model(model_name: ModelName):
    if model_name is ModelName.alexnet:
        return {"model_name": model_name, "message": "Deep Learning FTW!"}

    if model_name.value == "lenet":
        return {"model_name": model_name, "message": "LeCNN all the images"}

    return {"model_name": model_name, "message": "Have some residuals"}


@app.get("/sizes/{size}")
async def get_size(size: Size):
    return {"size": size, "name": size.name}


@app.get("/files/{file_path:path}")
async def read_file(file_path: str):
    return {"file_path": file_path}


@app.get("/typed/{item_id}")
async def read_typed(item_id: int) -> dict[str, int]:
    return {"item_id": item_id}
