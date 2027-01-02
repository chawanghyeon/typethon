def number(exc: Exception) -> int | None:
    if isinstance(exc, (FileNotFoundError, PermissionError)):
        return exc.errno
    return None

def two(exc: Exception) -> int | None:
    if not isinstance(exc, OSError):
        return None
    return exc.errno

def three(exc: Exception) -> int | None:
    if not isinstance(exc, (FileNotFoundError, PermissionError)):
        return None
    return exc.errno

def main() -> None:
    e = FileNotFoundError(2, "a")
    print(number(e), two(e), three(e))

if __name__ == "__main__":
    main()
