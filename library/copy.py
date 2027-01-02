__all__ = ["copy", "deepcopy"]


@separates
def deepcopy[T](x: T) -> T:
    copies_deep(1)
    made = raw_copy(x)
    copies_deep(-1)
    raw_own(raw_spot(made))
    return made


@shares
def copy[T](x: T) -> T:
    return raw_copy(x)
