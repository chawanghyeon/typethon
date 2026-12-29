import json


class ApiError(Exception):
    def __init__(self, status, body):
        super().__init__(f"HTTP {status}")
        self.status = status
        self.body = body


def fetch(text):
    try:
        body = json.loads(text)
    except ValueError:
        body = {"message": text}
    raise ApiError(400, body)


def report(text):
    try:
        fetch(text)
    except ApiError as err:
        shown = err.body.get("message", "none") if isinstance(err.body, dict) else str(err.body)
        print(err.status, shown)


def main():
    report("down")
    report('{"message": "late"}')
    report("[1, 2]")


if __name__ == "__main__":
    main()
