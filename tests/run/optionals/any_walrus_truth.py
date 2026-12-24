from typing import Any


def main() -> None:
    d: dict[str, Any] = {"a": [1], "b": None, "c": 0}
    for k in ("a", "b", "c", "z"):
        if m := d.get(k):
            print(k, m)
        if (q := d.get(k)) is not None:
            print("q", q)
    print([w for k in ("a", "b", "c") if (w := d.get(k))])


if __name__ == "__main__":
    main()
