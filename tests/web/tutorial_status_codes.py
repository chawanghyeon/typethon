from fastapi import FastAPI, status

app = FastAPI()


@app.post("/items/", status_code=201)
async def create_item(name: str):
    return {"name": name}


@app.post("/items-constant/", status_code=status.HTTP_201_CREATED)
async def create_item_constant(name: str):
    return {"name": name}


@app.delete("/items/{item_id}", status_code=204)
async def delete_item(item_id: int):
    return None


@app.delete("/items-constant/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item_constant(item_id: int):
    pass


@app.get("/accepted", status_code=202)
async def accepted():
    return {"status": "accepted"}


@app.put("/teapot", status_code=418)
async def teapot() -> dict[str, str]:
    return {"detail": "short and stout"}


@app.post("/created-list/", status_code=status.HTTP_201_CREATED)
def created_list() -> list[int]:
    return [1, 2]
