from __future__ import annotations


def main() -> None:
    groups: dict[str, list[int]] = {"a": [1]}
    rows: list[list[int]] = []
    rows.append(groups.get("a", []))
    print(rows)


if __name__ == "__main__":
    main()
