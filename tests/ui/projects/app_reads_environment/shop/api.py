import os

from fastapi import FastAPI

DB_PATH = os.environ.get("SHOP_DB", "shop.db")
app = FastAPI()


@app.get("/")
def root() -> dict[str, str]:
    return {"db": DB_PATH}
