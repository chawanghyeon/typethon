import sys
from io import BytesIO
from pathlib import Path

import requests

URL = sys.argv[1]
KIND = "multipart/form-data; boundary="


def show(r: requests.Response) -> None:
    got: dict[str, str] = r.json()
    print(got["type"].startswith(KIND), got["body"].replace(got["type"].removeprefix(KIND), "BOUND"))


def main() -> None:
    p = sys.argv[2]
    with open(p, "rb") as f:
        show(requests.post(URL + "/up", files={"doc": f}))
    with open(p, "rb") as f:
        show(requests.post(URL + "/up", files={"doc": ('a"c.txt', f, "text/plain")}))
    show(requests.post(URL + "/up", files={"doc": open(p, "rb")}))
    files = [("files", (Path(q).name, Path(q).read_bytes(), "application/octet-stream")) for q in [p, p]]
    show(requests.post(URL + "/up", files=files))
    show(requests.post(URL + "/up", files={"a": b"x", "b": b"y"}, data={"k": 1}))
    show(requests.post(URL + "/up", files={"a": ("x", "text")}))
    show(requests.post(URL + "/up", files={"a": (None, "text")}))
    show(requests.post(URL + "/up", files={"a": "text"}))
    show(requests.post(URL + "/up", files={"a": ("q", BytesIO(b"held"))}))
    kept = {"one": (Path(p).name, Path(p).read_bytes())}
    with requests.Session() as s:
        show(s.post(URL + "/up", files=kept))
        show(s.request("PUT", URL + "/up", files=kept, data={"a": ["1", "2"]}))
    maybe: dict[str, tuple[str, bytes]] | None = kept if len(sys.argv) > 1 else None
    show(requests.post(URL + "/up", files=maybe))
    print(requests.post(URL + "/up", files=None, json={"a": 1}).json()["type"])


if __name__ == "__main__":
    main()
