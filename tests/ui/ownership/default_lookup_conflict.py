from __future__ import annotations


def main() -> None:
    groups: dict[str, list[int]] = {"a": [1]}
    found = groups.get("a", [])
    groups["b"] = [2]
    print(found)


if __name__ == "__main__":
    main()
