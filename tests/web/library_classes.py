import io
import pathlib
import tempfile
from collections import Counter, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path as FilePath
from typing import Annotated, NewType

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Path, Response

UserId = NewType("UserId", int)
recent: deque[str] = deque(maxlen=3)


def joined(*parts: str) -> str:
    return "-".join(parts)


def labelled(prefix: str, **labels: str) -> str:
    return prefix + ",".join(f"{name}={labels[name]}" for name in sorted(labels))


def note(name: str) -> None:
    global recent
    recent.append(name)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    folder = pathlib.Path(tempfile.gettempdir()) / "typethon-library-classes"
    folder.mkdir(exist_ok=True)
    (folder / "hello.txt").write_text("hello\n", encoding="utf-8")
    yield


app = FastAPI(lifespan=lifespan)


def shared_folder() -> FilePath:
    return FilePath(tempfile.gettempdir(), "typethon-library-classes")


@app.get("/files/{name}")
async def read_file(
    name: Annotated[str, Path(pattern=r"^[a-z]+\.txt$")],
    folder: Annotated[FilePath, Depends(shared_folder)],
    background: BackgroundTasks,
) -> dict[str, str]:
    source = folder / name
    background.add_task(note, name)
    if not source.exists():
        raise HTTPException(status_code=404, detail=f"no {source.name}")
    return {"name": source.stem, "text": source.read_text(encoding="utf-8")}


@app.get("/recent")
async def read_recent(response: Response) -> list[str]:
    response.headers["x-label"] = labelled("seen:", count=str(len(recent)), last=recent[-1])
    return list(recent)


@app.get("/letters/{word}")
async def count_letters(word: str) -> dict[str, int]:
    counts = Counter(word)
    out = io.StringIO()
    out.write(joined(word, "x"))
    return {**{letter: counts[letter] for letter in sorted(counts)}, out.getvalue(): 0}


@app.get("/users/{user_id}")
async def read_user(user_id: UserId, after: UserId | None = None) -> dict[str, int | None]:
    return {"id": user_id, "after": after}
