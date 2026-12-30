from __future__ import annotations

import asyncio
import json
from collections import Counter, defaultdict, deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo


class RetryError(Exception):
    pass


@dataclass
class Job:
    name: str
    due: datetime
    zone: ZoneInfo | None = None
    tries: int = 0
    notes: list[str] = field(default_factory=list)

    def local(self) -> datetime:
        return self.due.astimezone(self.zone or UTC)

    def shifted(self, days: int) -> datetime:
        return datetime(self.due.year, self.due.month, self.due.day, 9, tzinfo=self.zone or UTC) + timedelta(days=days)


def attempts(run: Callable[[int], str], most: int) -> str:
    last: Exception | None = None
    for i in range(most):
        try:
            return run(i)
        except (ValueError, KeyError) as e:
            e.add_note(f"try {i}")
            last = e
        except RetryError as e:
            if i == most - 1:
                raise
            last = e
    raise RetryError(f"gave up after {most}") from last


def flaky(kinds: str) -> Callable[[int], str]:
    def run(i: int) -> str:
        kind = kinds[i]
        if kind == "v":
            raise ValueError("bad value")
        if kind == "k":
            raise KeyError("missing")
        if kind == "r":
            raise RetryError("again")
        return f"done at {i}"

    return run


def grouped(jobs: list[Job]) -> dict[str, list[str]]:
    found: defaultdict[str, list[str]] = defaultdict(list)
    for j in jobs:
        found[j.local().strftime("%a %z")].append(j.name)
    return {k: found[k].copy() for k in sorted(found)}


def windows(items: list[int], size: int) -> Iterator[tuple[int, ...]]:
    held: deque[int] = deque(maxlen=size)
    for i in items:
        held.append(i)
        if len(held) == size:
            yield tuple(held)


async def worker(name: str, queue: asyncio.Queue[int], seen: asyncio.Queue[str]) -> None:
    while True:
        n = await queue.get()
        try:
            if n % 3 == 0:
                raise ValueError(str(n))
            await asyncio.sleep(0)
            await seen.put(f"{name}:{n * n}")
        except ValueError as e:
            await seen.put(f"{name}!{e}")
        finally:
            queue.task_done()


async def pipeline() -> list[str]:
    queue: asyncio.Queue[int] = asyncio.Queue(maxsize=2)
    seen: asyncio.Queue[str] = asyncio.Queue()
    tasks = [asyncio.create_task(worker(f"w{i}", queue, seen)) for i in range(2)]
    for n in range(6):
        await queue.put(n)
    await queue.join()
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    out: list[str] = []
    while not seen.empty():
        out.append(seen.get_nowait())
    return sorted(s.partition(":")[2] or s.partition("!")[2] for s in out)


def summary(text: str) -> dict[str, Any]:
    data = json.loads(text)
    counts = Counter(str(row["kind"]) for row in data["rows"])
    total = sum((float(row.get("cost", 0)) for row in data["rows"]), 0.0)
    return {"kinds": dict(counts.most_common()), "total": round(total, 2), "first": data["rows"][0].get("kind")}


def main() -> None:
    for kinds in ("vkx", "vkr", "rrv", "rkk"):
        try:
            print(kinds, attempts(flaky(kinds), 3))
        except RetryError as e:
            print(
                kinds, e, repr(e.__cause__), getattr(e.__cause__, "__notes__", []) if e.__cause__ is not None else None
            )
    base = datetime(2024, 3, 30, 23, 30, tzinfo=UTC)
    jobs = [
        Job("a", base),
        Job("b", base, ZoneInfo("Asia/Seoul")),
        Job("c", base + timedelta(hours=2), ZoneInfo("Europe/Paris")),
    ]
    print(grouped(jobs), [j.shifted(1).isoformat() for j in jobs])
    print(list(windows([1, 2, 3, 4], 2)), date(2024, 2, 29).replace(year=2023, day=28))
    print(asyncio.run(pipeline()))
    print(json.dumps(summary('{"rows": [{"kind": "x", "cost": "1.25"}, {"kind": "y"}, {"kind": "x", "cost": 2}]}')))


if __name__ == "__main__":
    main()
