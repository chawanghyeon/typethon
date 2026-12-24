from typing import Any


class Kinds:
    UUID = "u"


def graded(score: Any) -> str:
    return "good" if score >= 90 else "bad"


def ranked(rows: list[dict[str, Any]]) -> tuple[str, int]:
    best = max(rows, key=lambda r: r["n"])
    return best["name"], sum(r["n"] for r in rows)


def page_before(cfg: dict[str, Any]) -> int:
    page = cfg["page"]
    page -= 1
    return page


def main() -> None:
    rows: list[dict[str, Any]] = [{"n": 1, "name": Kinds.UUID}]
    print(graded(95), ranked(rows), page_before({"page": 3}))


if __name__ == "__main__":
    main()
