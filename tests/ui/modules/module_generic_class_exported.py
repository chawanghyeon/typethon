from dataclasses import dataclass
from typing import Generic, TypeVar

__all__ = ["Box"]

T = TypeVar("T")


@dataclass
class Box(Generic[T]):
    value: T
