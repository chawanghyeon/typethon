from datetime import date, datetime, time


def shown(text: str) -> None:
    try:
        print(repr(datetime.fromisoformat(text)))
    except ValueError as e:
        print("datetime", str(e)[:60])
    try:
        print(repr(time.fromisoformat(text)))
    except ValueError as e:
        print("time", str(e)[:60])


def main() -> None:
    for sep in ("\uac00", "\U0001f600", "\u00e9", " ", "+", "T", "\0"):
        shown(f"2024-01-01{sep}01:02")
        shown(f"20240101{sep}0102")
    for zone in ("+00:00:00.5", "-00:00:00.000001", "+00:00:01.5", "+00:00", "-00:00", "Z"):
        shown(f"01:02{zone}")
        shown(f"2024-01-01T01:02{zone}")
    shown("00:00:00." + "1" * 70)
    shown("2024-01-01T00:00:00." + "1" * 3000 + "+09:00")
    shown("00:00:00." + "1" * 70 + "x")
    for text in ("2024-01-01" + "0" * 100, "2024-01-0\uac00", "\uac00", "", "T", "2024-W01-1", "20240101", "2024-W0"):
        shown(text)
        try:
            print(repr(date.fromisoformat(text)))
        except ValueError as e:
            print(str(e)[:60])


if __name__ == "__main__":
    main()
