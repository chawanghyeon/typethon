def total(xs: list[int]) -> int:
    out = 0
    for x in xs:
        out += x
    return out


def size(xs: list[int]) -> int:
    return total([1 for _ in xs])
