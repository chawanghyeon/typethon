from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse

some_file_path = "tests/web/data/notes.txt"
app = FastAPI()


@app.get("/", response_class=FileResponse)
async def main() -> str:
    return some_file_path


@app.get("/json-or-dict", response_model=None)
async def json_or_dict(kind: str = "dict") -> JSONResponse | dict[str, str]:
    if kind == "response":
        return JSONResponse(content={"message": "Here's your interdimensional portal."})
    return {"message": "Hello World"}
