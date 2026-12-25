from typing import Any


def rows(data: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for date, stars in sorted(data["earnings"].items(), key=lambda item: item[0]):
        out.append(f"{date} {stars}")
    for date, _ in sorted(data["earnings"].items(), key=lambda item: str(item[1]), reverse=True):
        out.append(date)
    return out


def main() -> None:
    data: dict[str, Any] = {"earnings": {"b": 1, "a": [2, {"x": None}]}}
    print(rows(data), list(data["earnings"].items()))
    pairs = sorted(data["earnings"].items(), key=lambda item: item[0])
    print(pairs, data)
    sizes = (len(pairs),) if pairs else ()
    print(sizes, len(tuple(sizes)), ("a", "b") if not pairs else ())


if __name__ == "__main__":
    main()
