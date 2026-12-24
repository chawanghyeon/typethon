import json


def walk(text: str) -> int:
    page, last = 0, None
    while True:
        if last is not None and page >= last:
            break
        page += 1
        found = json.loads(text)
        last = found.missing.lower()
    return page


def main() -> None:
    print(walk("3"))


if __name__ == "__main__":
    main()
