from typing import Annotated, TypeVar

T = TypeVar("T")

inout = Annotated[T, "inout"]
own = Annotated[T, "own"]
borrow = Annotated[T, "borrow"]
