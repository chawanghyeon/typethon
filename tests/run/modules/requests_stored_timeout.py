import requests


class Failed(Exception):
    pass


def attempt(kind: int) -> None:
    try:
        if kind == 0:
            raise requests.ConnectTimeout("connect")
        if kind == 1:
            raise requests.ReadTimeout("read")
        raise requests.ConnectionError("refused")
    except requests.RequestException as e:
        raise Failed(f"attempt {kind}") from e


def main() -> None:
    kept: list[Exception] = []
    for kind in range(3):
        try:
            attempt(kind)
        except Failed as e:
            print(e, isinstance(e.__cause__, requests.Timeout), isinstance(e.__cause__, requests.ConnectionError))
    try:
        raise requests.ConnectTimeout("late")
    except Exception as e:
        print(isinstance(e, requests.Timeout))
        kept.append(e)
    print(isinstance(kept[0], requests.Timeout), [isinstance(e, requests.Timeout) for e in kept])


if __name__ == "__main__":
    main()
