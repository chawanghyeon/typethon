import os
from typing import List

NAME = os.environ["NAME"]


def total(xs: List[int]) -> int:
    try:
        print(NAME)
    except:
        pass
    return sum(xs)
