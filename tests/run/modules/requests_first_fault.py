import requests


def tried(step: str) -> None:
    try:
        if step == "timeout":
            requests.get("nowhere/a", timeout=0)
        elif step == "header":
            requests.get("nowhere/a", headers={"X-Mine": "a\nb"}, timeout=1)
        elif step == "body":
            requests.post("nowhere/a", json={"k": float("nan")}, timeout=1)
        else:
            requests.post("http://127.0.0.1/", headers={"X-Mine": "a\nb"}, json={"k": float("nan")}, timeout=0)
    except (requests.RequestException, ValueError) as e:
        print(step, type(e).__name__)


def main() -> None:
    for step in ("timeout", "header", "body", "all but the url"):
        tried(step)


if __name__ == "__main__":
    main()
