import os
from collections.abc import Callable


def put(name: str, value: str) -> None:
    os.environ[name] = value


def drop(name: str) -> None:
    del os.environ[name]


def read(name: str) -> str | None:
    return os.environ.get(name)


def folders(top: str) -> list[str]:
    return sorted(os.path.relpath(root, top) for root, _, _ in os.walk(top))


def size(path: str) -> int:
    return os.stat(path).st_size


def told(read: Callable[[str], int], path: str) -> str:
    try:
        return str(read(path))
    except OSError as e:
        return f"{type(e).__name__} {e.errno} {e.strerror} {e.filename == path}"


def moved(old: str, new: str) -> None:
    os.rename(old, new)
