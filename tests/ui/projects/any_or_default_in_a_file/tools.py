import json
from typing import Any
















def model_of(text: str) -> str:
    payload: Any = json.loads(text)
    return (payload.get("model") or "").lower()


class Command:
    def __init__(self, args):
        self.name: str = args.name
