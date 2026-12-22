from fastapi import APIRouter, FastAPI, UploadFile

app = FastAPI(max_body_size=64)
uploads = APIRouter(prefix="/uploads", max_body_size=400)


@app.post("/items")
def create_item(item: dict):
    return item


@app.get("/ping")
def ping():
    return {"ok": True}


@uploads.post("/")
def upload(file: UploadFile):
    return {"filename": file.filename, "size": file.size}


@uploads.post("/small", max_body_size=120)
def small_upload(file: UploadFile):
    return {"filename": file.filename, "size": file.size}


app.include_router(uploads)
