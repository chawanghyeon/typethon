from fastapi import FastAPI

app = FastAPI()
sub = FastAPI()

app.mount("/{path}", sub)
