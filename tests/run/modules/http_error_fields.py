import urllib.error


def reason(exc: Exception) -> str:
    code = exc.code if isinstance(exc, urllib.error.HTTPError) else None
    why = exc.reason if isinstance(exc, urllib.error.URLError) else str(exc)
    return f"{code} {why}"


def number(exc: Exception) -> int | None:
    if not isinstance(exc, (FileNotFoundError, PermissionError)):
        return None
    return exc.errno


def main() -> None:
    print(reason(ValueError("a")), reason(urllib.error.URLError("no")))
    try:
        open("/nowhere/x")
    except Exception as e:
        print(number(e))
        if isinstance(e, OSError):
            print(e.strerror, e.filename)
    try:
        raise urllib.error.URLError("gone")
    except (ValueError, OSError) as e:
        if isinstance(e, urllib.error.URLError):
            print(e.reason)


if __name__ == "__main__":
    main()
