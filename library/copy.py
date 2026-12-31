__all__ = ["copy", "deepcopy"]


@separates
def deepcopy[T](x: T) -> T:
    made = raw_copy(x)
    raw_own(raw_spot(made))
    return made


@shares
def copy[T](x: T) -> T:
    return raw_copy(x)
