import argparse

import uvicorn
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
def root():
    return {"ok": True}


def serve(port: int, reload: bool) -> None:
    uvicorn.run(app, port=port, reload=reload)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()
    if args.port > 1:
        serve(args.port, False)
    else:
        print("no")


if __name__ == "__main__":
    main()
