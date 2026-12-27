import tinypkg
from tinypkg import TinyError, vec


def ops() -> None:
    print(vec(1, 2) + 1, 5 + vec(1), -vec(3), vec(1, 2) @ vec(3, 4))
    n: int = vec(4, 5, 6)[1]
    print(n, vec(4, 5, 6)[1:], vec(4, 5, 6)[::-1], vec(4, 5, 6)[0, 2], vec(7)[-1] + 1)
    print(vec(1, 2) == 1, vec(1) < vec(2), 1 in vec(1, 2), 1 not in vec(1, 2))
    print(tinypkg.nothing() is None, tinypkg.nothing() is not None)
    if vec():
        print("not empty")
    if not vec():
        print("empty")
    x = 2.5 * float(vec(1, 2)[0]) + float(vec(3)[0])
    print(x, tinypkg.table()["b"], tinypkg.table()["a"] + 1)
    t = str(vec(1)) + "!"
    print(t, f"{vec(2)!r} {vec(3.14159)[0]:.2f}", 1 if vec(1) else 2)


def errors(kind: str) -> str:
    try:
        tinypkg.fail(kind)
    except tinypkg.IndexTiny as e:
        return f"tiny index {e}"
    except (KeyError, TinyError) as e:
        return f"tiny {e} {e!r}"
    except ValueError as e:
        return f"value {e}"
    return "none"


def late(kind: str) -> None:
    try:
        tinypkg.fail(kind)
    except IndexError as e:
        print("index", e)


def main() -> None:
    ops()
    for kind in ["own", "index", "x"]:
        print(errors(kind))
    late("index")
    late("own")
