import pool as _pool


def load(have: dict[str, list[str]]):
    if not have:
        return {"a": _pool.A, "b": _pool.B}
    return have


def show(have: dict[str, list[str]]):
    comps = have.get("a") or _pool.A
    return comps


if __name__ == "__main__":
    print(load({}), show({}))
