import json
from datetime import date


def main() -> None:
    today = date(2026, 8, 20)
    print(json.loads("[1]"))
    for serial, raw, on in [("PT-7", 109.7, today), ("PT-7", 100, today)]:
        print(serial, raw, on)
        print(f"{raw:>6} {on}")


if __name__ == "__main__":
    main()
