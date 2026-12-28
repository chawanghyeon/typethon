from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def root() -> dict[str, str]:
    return {"hello": "world"}


def main() -> None:
    print("starting")


if __name__ == "__main__":
    main()
