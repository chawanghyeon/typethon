from datetime import datetime, time

MOMENTS = [
    "2024-01-01T",
    "2024-01-01 ",
    "20240101T",
    "2024-01-01T10:00+05",
    "2024-01-01T10:00+05:30",
    "2024-01-01T10:00+0530",
    "2024-01-01T10:00-05:30:15",
    "2024-01-01T10:00+05:30x",
    "2024-01-01T10:00+05:30:",
    "2024-01-01T10:00+0530x",
    "2024-01-01T10:00+05:30:15x",
    "2024-01-01T10:00+05:30:15.123456x",
    "2024-01-01T10:00+05x",
    "2024-01-01T10:00+5",
    "2024-01-01T10:00+",
    "it's not a date",
    "tab\there",
]


def moment(text: str) -> str:
    try:
        return datetime.fromisoformat(text).isoformat()
    except ValueError as e:
        return str(e)


def clock(text: str) -> str:
    try:
        return time.fromisoformat(text).isoformat()
    except ValueError as e:
        return str(e)


def main() -> None:
    for text in MOMENTS:
        print(moment(text))
    for text in ["10:00+05:30", "10:00+05:30x", "10:00+05", "10:00:00.5+0530!", "가" * 90]:
        print(clock(text))


if __name__ == "__main__":
    main()
