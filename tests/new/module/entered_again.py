CALLS = 0
LIMIT = 9


def tiny() -> int:
    return 1


def deep(n: int, tell: bool) -> int:
    if tell:
        print("deep", flush=True)
    return deep(n - 1, False) + 1 if n > 0 else 0


def bump() -> int:
    global CALLS
    CALLS += 1
    return CALLS


def refuse() -> None:
    raise ValueError("a\0b")
