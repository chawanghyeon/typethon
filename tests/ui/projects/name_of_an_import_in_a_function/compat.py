def show(x: int) -> str:
    import json

    return json.dumps(x)


def doubled(n: int) -> int:
    from tools import twice

    return twice(n)
