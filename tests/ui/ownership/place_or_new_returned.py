from __future__ import annotations


def pick(names: dict[str, list[str]], key: str) -> list[str]:
    return names[key] if key in names else []


def main() -> None:
    print(pick({"a": ["b"]}, "a"))


if __name__ == "__main__":
    main()
