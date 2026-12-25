from typing import Any


def ranked(names: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for name in names:
        rows.append({"name": name, "size": len(name), "note": None})
    rows.sort(key=lambda row: row["name"])
    print(sum(row["size"] for row in rows))
    return rows


def main() -> None:
    print([row["name"] for row in ranked(["pear", "fig"])])


if __name__ == "__main__":
    main()
