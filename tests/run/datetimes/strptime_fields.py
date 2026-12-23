from datetime import datetime

CASES = [
    ("2024-060", "%Y-%j"),
    ("2024-366", "%Y-%j"),
    ("2023 7", "%Y %j"),
    ("2023-000", "%Y-%j"),
    ("0000-5", "%Y-%j"),
    ("300", "%j%H"),
    ("2024110", "%Y%m%d"),
    ("20241", "%Y%m%d"),
    ("112", "%H%M"),
    ("1:2:3", "%H:%M:%S"),
    ("12:30:59", "%H:%M:%S"),
    ("12:30:60", "%H:%M:%S"),
    ("12:30:61", "%H:%M:%S"),
    ("12:30:62", "%H:%M:%S"),
    ("2024-01-01t10", "%Y-%m-%dT%H"),
    ("MARCH 09", "%B %d"),
    ("Jan  5", "%b %d"),
    (" 7", "%d"),
    ("5   pm", "%I %p"),
    ("12 am", "%I %p"),
    ("13 pm", "%H %p"),
    ("10%", "%H%%"),
    ("4.05", "%S.%f"),
    ("10:00 Z", "%H:%M %z"),
    ("10:00 z", "%H:%M %z"),
    ("10:00 +0130", "%H:%M %z"),
    ("10:00 -01:30:15.5", "%H:%M %z"),
    ("10:00 +013015", "%H:%M %z"),
    ("10:00 +01:3015", "%H:%M %z"),
    ("10:00 +0130:15", "%H:%M %z"),
    ("10:00 +2500", "%H:%M %z"),
    ("2024 1", "%Y %q"),
    ("2024", "%Y%"),
    ("it's", "%Y"),
    ("2024 and it's more", "%Y"),
    ("한국어" * 60, "%Y"),
    ("2024" + "한국어" * 60, "%Y"),
]


def read(text: str, form: str) -> str:
    try:
        return str(datetime.strptime(text, form))
    except ValueError as e:
        told = str(e)
        return told if told.startswith("time data") or told.startswith("unconverted") else "ValueError"


def main() -> None:
    for text, form in CASES:
        print(form, read(text, form))


if __name__ == "__main__":
    main()
