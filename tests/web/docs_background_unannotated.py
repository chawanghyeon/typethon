from fastapi import BackgroundTasks, FastAPI

app = FastAPI()

log: list[str] = []


def write_notification(email: str, message="") -> None:
    global log
    log.append(f"notification for {email}: {message}")


def write_count(email: str, times=1, loud=False) -> None:
    global log
    log.append(f"{email} x{times} {loud}")


@app.post("/send-notification/{email}")
async def send_notification(email: str, background_tasks: BackgroundTasks):
    background_tasks.add_task(write_notification, email, message="some notification")
    background_tasks.add_task(write_count, email, times=3, loud=True)
    return {"message": "Notification sent in the background"}


@app.get("/log")
async def read_log():
    return log
