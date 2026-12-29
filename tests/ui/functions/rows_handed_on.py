import sqlite3
import json
import sys


def build(date, rows):
    lines = [f"Total sessions: {len(rows)}"]
    projects = {}
    for row in rows:
        (
            _,
            project,
            files_j,
        ) = row
        files = json.loads(files_j)
        if project not in projects:
            projects[project] = []
        projects[project].append(f"{len(files)}")
    for project, parts in projects.items():
        lines.append(project + ":" + ",".join(parts))
    return "\n".join(lines)


def show(date):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE s (a TEXT, b TEXT, c TEXT)")
    db.execute("INSERT INTO s VALUES ('1', 'p', '[1, 2]')")
    rows = db.execute("SELECT * FROM s").fetchall()
    db.close()
    if not rows:
        sys.exit(1)
    prompt = build(date, rows)
    print(prompt)


if __name__ == "__main__":
    show("x")
