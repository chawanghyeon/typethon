from fastapi import BackgroundTasks, FastAPI

from typethon import inout, own

app = FastAPI()
KEPT: dict[str, list[str]] = {}
NOTES: list[str] = []


def keep(rows: own[list[str]], name: str) -> None:
    global KEPT
    KEPT[name] = rows


async def add_total(rows: inout[list[int]], name: str) -> None:
    global NOTES
    total = sum(rows)
    rows.append(total)
    NOTES.append(f"{name} {rows}")


def note(text: str, /, times: int = 1, *, mark: str, end: str = ".") -> None:
    global NOTES
    NOTES.append(text * times + mark + end)


@app.post("/keep/{name}")
async def keep_later(name: str, tasks: BackgroundTasks) -> dict[str, int]:
    rows = [name, name.upper()]
    count = len(rows)
    tasks.add_task(keep, rows, name)
    return {"queued": count}


@app.post("/total/{name}")
async def total_later(name: str, tasks: BackgroundTasks) -> str:
    tasks.add_task(add_total, [1, 2, 3], name)
    tasks.add_task(add_total, [4], name=name)
    return name


@app.post("/note/{text}")
async def note_later(text: str, tasks: BackgroundTasks) -> str:
    tasks.add_task(note, text, 2, mark="!")
    tasks.add_task(note, text, mark="?", end="")
    return text


@app.get("/kept")
async def kept() -> dict[str, list[str]]:
    return KEPT


@app.get("/notes")
async def notes() -> list[str]:
    return NOTES
