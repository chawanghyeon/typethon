from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def load(key: str) -> str:
    try:
        zone = ZoneInfo(key)
        return f"{zone.key} {zone} {zone!r}"
    except ZoneInfoNotFoundError as e:
        return f"not found: {e}"
    except ValueError as e:
        return f"invalid: {e}"


def lookup(key: str) -> str:
    try:
        return ZoneInfo(key).key
    except LookupError as e:
        return f"lookup: {type(e).__name__}"


def main() -> None:
    for key in ["Asia/Seoul", "America/New_York", "Europe/London", "Australia/Lord_Howe", "UTC", "Asia/Kolkata"]:
        print(load(key))
    for key in ["Nowhere/City", "Asia/Nowhere", "/etc/localtime", "../zoneinfo/UTC", "Asia/../Asia/Seoul"]:
        print(load(key))
    for key in ["Asia//Seoul", "Asia/Seoul/", "./UTC", ""]:
        print(load(key))
    print(lookup("Asia/Seoul"), lookup("Nowhere/City"))
    seoul = ZoneInfo("Asia/Seoul")
    print(seoul == ZoneInfo("Asia/Seoul"), seoul != ZoneInfo("UTC"), seoul == ZoneInfo("UTC"))
    zones: dict[str, ZoneInfo] = {"seoul": seoul, "utc": ZoneInfo("UTC")}
    print(zones, [seoul, ZoneInfo("Asia/Kolkata")])
    print(str(seoul), repr(seoul), seoul.key, len(seoul.key))


if __name__ == "__main__":
    main()
