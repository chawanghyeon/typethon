import uvicorn
from fastapi import FastAPI

app = FastAPI()
stock: dict[str, int] = {"apple": 3}


@app.post("/stock/{name}")
def add_stock(name: str) -> dict[str, int]:
    global stock
    stock[name] = stock.get(name, 0) + 1
    return {name: stock[name]}


def main() -> None:
    for name in stock:
        print("serving", name)
        uvicorn.run(app)


if __name__ == "__main__":
    main()
