__all__ = ["copy", "deepcopy"]


def deepcopy[T](x: T) -> T:
    return raw_copy(x)


@shares
def copy[T](x: T) -> T:
    return raw_copy(x)
