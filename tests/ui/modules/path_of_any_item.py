import json
import os
from pathlib import Path
from typing import Any


def save(path, data, mode=None) -> None:
    path.write_text(json.dumps(data))
    if mode is not None:
        os.chmod(path, mode)


def remove(paths) -> int:
    n = 0
    for p in paths:
        p = Path(p)
        if p.is_dir():
            n += 1
    return n


def main() -> None:
    save(Path("/tmp/typethon_a2.json"), {"a": 1}, 0o600)
    d: Any = json.loads('{"p": ["/tmp"]}')
    print(remove(d["p"]))


if __name__ == "__main__":
    main()
