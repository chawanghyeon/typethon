from __future__ import annotations


def main() -> None:
    groups: dict[str, list[int]] = {}
    groups.get("a", []).append(1)
    print(groups)


if __name__ == "__main__":
    main()
