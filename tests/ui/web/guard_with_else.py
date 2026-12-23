import uvicorn
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
def home() -> dict[str, str]:
    return {"a": "b"}


if __name__ == "__main__":
    uvicorn.run(app)
else:
    print("imported")
