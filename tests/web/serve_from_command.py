import argparse
import os
import sys

import uvicorn
from fastapi import FastAPI

app = FastAPI(title=os.getenv("SHOP_TITLE", "shop"))
stock: dict[str, int] = {"apple": 3, "pear": 0}


@app.get("/stock/{name}")
def read_stock(name: str) -> dict[str, int]:
    return {name: stock.get(name, 0)}


@app.post("/stock/{name}")
def add_stock(name: str) -> dict[str, int]:
    global stock
    stock[name] = stock.get(name, 0) + 1
    return {name: stock[name]}


def serve(host: str, port: int, level: str) -> None:
    uvicorn.run(app, host=host, port=port, log_level=level)


def main() -> int:
    parser = argparse.ArgumentParser(prog="shop")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8128)
    parser.add_argument("--level", default="info")
    parser.add_argument("--check", action="store_true", help="count the stock and stop")
    args = parser.parse_args()
    if args.check:
        missing = [name for name, count in stock.items() if count == 0]
        print("missing:", ", ".join(missing))
        return len(missing)
    print(f"serving {len(stock)} names", flush=True)
    serve(args.host, args.port, args.level)
    print("stopped with", sum(stock.values()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
