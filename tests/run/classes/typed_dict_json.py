import io
import json
from typing import Any, NotRequired, TypedDict


class Task(TypedDict):
    id: int
    title: str
    done: bool
    note: NotRequired[str]


class Board(TypedDict):
    name: str
    tasks: list[Task]
    scores: dict[str, float]
    owner: str | None


def load(text: str) -> list[Task]:
    return json.load(io.StringIO(text))


def one(text: str) -> Task:
    return json.loads(text)


def save(tasks: list[Task]) -> str:
    out = io.StringIO()
    json.dump(tasks, out, indent=2, ensure_ascii=False)
    return out.getvalue()


def written() -> None:
    first: Task = {"id": 1, "title": "écrire", "done": False}
    second: Task = {"done": True, "note": "n", "title": "b", "id": 2}
    print(json.dumps(first), json.dumps(second), json.dumps(second, sort_keys=True))
    print(save([first, second]))
    named: dict[str, Task] = {"a": {"id": 3, "title": "c", "done": False}}
    named["a"]["note"] = "late"
    print(json.dumps(named))
    held: dict[str, Any] = {"task": one('{"title": "t", "id": 4, "done": true}'), "n": 1}
    print(held, held["task"]["title"], json.dumps(held))


def read() -> None:
    tasks = load('[{"title": "x", "done": true, "id": 5}, {"id": 6, "title": "y", "done": false, "note": "z"}]')
    for task in tasks:
        print(task, task["id"] + 1, task.get("note"), "note" in task)
    if "note" in tasks[1]:
        del tasks[1]["note"]
    tasks[0]["note"] = "added"
    print(tasks, json.dumps(tasks))
    print(load(save(tasks)) == tasks)
    board: Board = json.loads('{"name": "n", "owner": null, "tasks": [], "scores": {"a": 1.5}}')
    board["tasks"].append({"id": 7, "title": "q", "done": False})
    print(board, json.dumps(board))


def main() -> None:
    written()
    read()


if __name__ == "__main__":
    main()
