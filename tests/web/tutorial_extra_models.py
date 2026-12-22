from typing import Union

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class UserBase(BaseModel):
    username: str
    email: str
    full_name: str | None = None


class UserIn(UserBase):
    password: str


class UserOut(UserBase):
    pass


class UserInDB(UserBase):
    hashed_password: str


def fake_password_hasher(raw_password: str) -> str:
    return "supersecret" + raw_password


def fake_save_user(user_in: UserIn) -> UserInDB:
    hashed_password = fake_password_hasher(user_in.password)
    user_in_db = UserInDB(
        username=user_in.username,
        email=user_in.email,
        full_name=user_in.full_name,
        hashed_password=hashed_password,
    )
    print("User saved! ..not really")
    return user_in_db


@app.post("/user/", response_model=UserOut)
async def create_user(user_in: UserIn):
    user_saved = fake_save_user(user_in)
    return user_saved


@app.post("/user-typed/")
async def create_user_typed(user_in: UserIn) -> UserOut:
    user_saved = fake_save_user(user_in)
    return user_saved


class BaseItem(BaseModel):
    description: str
    type: str


class CarItem(BaseItem):
    type: str = "car"


class PlaneItem(BaseItem):
    type: str = "plane"
    size: int


cars = {"item1": CarItem(description="All my friends drive a low rider")}
planes = {"item2": PlaneItem(description="Music is my aeroplane, it's my aeroplane", size=5)}


@app.get("/cars/{item_id}", response_model=Union[PlaneItem, CarItem])
async def read_car(item_id: str):
    return cars[item_id]


@app.get("/planes/{item_id}", response_model=Union[PlaneItem, CarItem])
async def read_plane(item_id: str):
    return planes[item_id]


class Item(BaseModel):
    name: str
    description: str


list_items = [
    Item(name="Foo", description="There comes my hero"),
    Item(name="Red", description="It's my aeroplane"),
]


@app.get("/items/", response_model=list[Item])
async def read_items():
    return list_items


@app.get("/arbitrary", response_model=dict[str, float])
async def read_arbitrary():
    return {"foo": 2.3, "bar": 3.4}
