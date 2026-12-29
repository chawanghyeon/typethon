import json
from collections import defaultdict
from typing import Any


def grouped(jobs: list[dict[str, Any]]) -> int:
    by_name = defaultdict(list)
    for job in jobs:
        by_name[job["name"]].append(job)
    order = defaultdict(dict)
    for i, rec in enumerate(jobs):
        order[rec.get("env", "")][rec["run"]] = i
    counts = defaultdict(int)
    for job in jobs:
        counts[job["name"]] += 1
    tries = defaultdict(lambda: [0, 0])
    for job in jobs:
        tries[job["name"], job.get("env", "")][0] += 1
    for attempts in by_name.values():
        attempts.sort(key=lambda j: str(j["run"]))
    return len(by_name) + len(order) + len(counts) + len(tries)


def main() -> None:
    print(grouped(json.loads('[{"name": "a", "run": "1"}, {"name": "a", "run": "0"}]')))


if __name__ == "__main__":
    main()
