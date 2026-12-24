from fastapi import BackgroundTasks, FastAPI

app = FastAPI()

notifications: list[str] = []


def write_notification(email: str, message: str = "") -> None:
    global notifications
    notifications.append(f"notification for {email}: {message}")


@app.post("/send-notification/{email}")
async def send_notification(email: str, background_tasks: BackgroundTasks) -> dict[str, str]:
    background_tasks.add_task(write_notification, email, message="some notification")
    return {"message": "Notification sent in the background"}


@app.post("/send-twice/{email}")
async def send_twice(email: str, background_tasks: BackgroundTasks, q: str | None = None) -> dict[str, str]:
    background_tasks.add_task(write_notification, email, message="first")
    background_tasks.add_task(write_notification, email, message=q or "second")
    return {"message": "queued two"}


@app.get("/notifications")
async def read_notifications() -> list[str]:
    return notifications
