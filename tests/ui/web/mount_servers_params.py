from fastapi import FastAPI

app = FastAPI()
sub = FastAPI(servers=[{"url": "https://example.com"}])

app.mount("/tenants/{tenant}", sub)
