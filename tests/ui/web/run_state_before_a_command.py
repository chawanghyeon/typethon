import sys

import uvicorn
from fastapi import FastAPI, Request

app = FastAPI()
app.state.visits = 0


@app.get("/")
def root(request: Request) -> dict[str, int]:
    request.app.state.visits += 1
    return {"visits": request.app.state.visits}


if __name__ == "__main__":
    print("arguments:", len(sys.argv))
    uvicorn.run(app)
