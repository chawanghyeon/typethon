import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class Item:
    name: str
    raw: bytes

    def data(self) -> Any:  # noqa: ANN401
        return json.loads(self.raw)


def main() -> None:
    raw = '{"a": [1, 2.5, "é"], "b": null}'.encode()
    data = json.loads(raw)
    print(data, data["a"][2])
    counts: dict[str, int] = json.loads(b'{"x": 1, "y": 2}')
    print(counts)
    print(json.loads(b"\xef\xbb\xbf[1]"), Item("a", b"[true]").data())
    path = Path("json_loads_bytes.tmp")
    path.write_bytes(raw)
    with open(path, "rb") as f:
        print(json.load(f))
    print(json.loads(path.read_bytes())["b"])
    path.unlink()
    try:
        json.loads(b"[1,")
    except json.JSONDecodeError as e:
        print(e)
    try:
        json.loads(b'"\xff"')
    except UnicodeDecodeError:
        print("not utf-8")


if __name__ == "__main__":
    main()
