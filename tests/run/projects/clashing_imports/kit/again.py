import json as os


def text() -> str:
    return os.dumps({"a": 1})
