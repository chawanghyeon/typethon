import json
from typing import Any


def main() -> None:
    history: list[dict[str, Any]] = json.loads('[{"env": "a", "run": "1"}, {"run": "2"}]')
    total = {(rec.get("env", ""), rec.get("run", f"#{i}")) for i, rec in enumerate(history)}
    named = {(rec["run"], 1): 2 for rec in history}
    seen = set()
    for rec in history:
        seen.add((rec["run"], rec.get("env", "")))
    print(len(total), named, len(seen))


if __name__ == "__main__":
    main()
