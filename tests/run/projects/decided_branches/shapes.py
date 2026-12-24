from dataclasses import dataclass

try:
    from typing import NamedTupleThatNeverWas
except ImportError:
    from typing import NamedTuple as NamedTupleThatNeverWas


@dataclass
class Shape:
    width: float
    height: float


class Size(NamedTupleThatNeverWas):
    width: float


def area(shape: Shape) -> float:
    return shape.width * shape.height
