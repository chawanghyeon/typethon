import builtins
import concurrent.futures
import gc
import multiprocessing
import pickle
import types
import weakref
from array import array
from functools import cached_property
from importlib import resources


class Table:
    size: int

    def __init__(self) -> None:
        self.size = 1

    @cached_property
    def total(self) -> int:
        return self.size
