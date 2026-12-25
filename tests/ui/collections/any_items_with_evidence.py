from typing import Any


def analysed(rows: list[dict[str, Any]]) -> dict[str, Any]:
    found = {"total": 0, "names": [], "ratio": 0.0, "note": ""}
    for row in rows:
        found["total"] += 1
        found["note"] += "-"
        found["names"].append(row["name"])
        if row["score"] > 3:
            found["ratio"] = found["total"] / len(rows)
    if found["total"] >= 2:
        found["total"] -= len(rows) - 1
    return found


def best(rows: list[dict[str, Any]]) -> dict[str, int]:
    seen = {}
    for row in rows:
        name = row.get("name")
        if not name:
            continue
        if name not in seen or len(rows) > seen[name]:
            seen[name] = 1
    return seen


def names(rows: list[dict[str, Any]]) -> int:
    known = set()
    for row in rows:
        name = row["name"]
        known.add(name)
    return len(known)


def main() -> None:
    rows: list[dict[str, Any]] = [{"name": "x", "score": 2}, {"name": "y", "score": 5.5}]
    print(analysed(rows), best(rows), names(rows))


if __name__ == "__main__":
    main()
