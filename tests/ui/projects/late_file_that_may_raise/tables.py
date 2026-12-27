from pathlib import Path

Row = dict[str, list[int]]
COLUMNS = {"name": 20, "size": 8}
ORDER = ["name", "size"]
VERSION = "1.4".split(".")[0]
HERE = Path("a") / "b"
WIDTH = COLUMNS["name"] + COLUMNS["size"] // 2 + len(ORDER[1:]) + int(VERSION) % 7


def width() -> int:
    rows: Row = {"a": [WIDTH]}
    return rows["a"][0] + len(str(HERE))
