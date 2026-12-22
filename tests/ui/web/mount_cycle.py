from fastapi import FastAPI

app = FastAPI()
other = FastAPI()

app.mount("/other", other)
other.mount("/app", app)
