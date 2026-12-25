import collections as c
import csv as table
import dataclasses as dc
import datetime as dt
import decimal as d
import enum as en
import fractions as fr
import functools as ft
import hashlib as h
import itertools as it
import json as js
import logging as log
import math as m
import os as o
import os.path as osp
import pathlib as pl
import random as rnd
import re as rx
import statistics as st
import subprocess as sp
import sys as system
import tempfile as tmp
import time as tm
import typing as t
import urllib.parse as up
import uuid as uid
import zoneinfo as zi
from datetime import datetime


@dc.dataclass
class P:
    x: int = 0


class K(en.Enum):
    A = 1


def add(a: int, b: int) -> int:
    return a + b


def main() -> None:
    v: t.Any = js.loads("[1]")
    print(v, c.Counter("aab"), table.QUOTE_ALL, P(1), d.Decimal("1.5"), K.A, fr.Fraction(1, 2))
    print(ft.reduce(add, [1, 2]), h.sha256(b"a").hexdigest()[:5], list(it.chain([1], [2])))
    print(datetime(2020, 1, 1) + dt.timedelta(days=1), dt.date(2020, 1, 1), dt.datetime.min == datetime.min)
    print(log.INFO, m.pi, o.sep, osp.join("a", "b"), pl.Path("a") / "b", rnd.Random(1).random(), rx.sub("a", "b", "aa"))
    print(
        st.mean([1.0, 2.0]),
        sp.run(["true"], check=True).returncode,
        system.maxsize,
        tm.gmtime(0).tm_year,
        up.quote("a b"),
    )
    print(uid.UUID("12345678-1234-5678-1234-567812345678"), zi.ZoneInfo("UTC"))
    with tmp.TemporaryDirectory() as folder:
        print(osp.isdir(folder))


if __name__ == "__main__":
    main()
