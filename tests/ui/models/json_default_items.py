import json
from datetime import date


def main() -> None:
    days = [date(2024, 1, 2)]
    print(json.dumps({"days": days}, default=str))


if __name__ == "__main__":
    main()
