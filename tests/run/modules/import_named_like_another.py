import copy as c
import json as os
import math as random
import os.path as p
import random as r
import tempfile
import textwrap as time
import time as t
from shutil import copy


def copied(folder: str, text: str) -> str:
    first, second = p.join(folder, "first"), p.join(folder, "second")
    with open(first, "w") as out:
        out.write(text)
    copy(first, second)
    with open(second) as made:
        return made.read()


def main() -> None:
    print(p.join("a", "b"), os.dumps([1]))
    print(random.sqrt(4.0), r.Random(1).random())
    print(time.dedent("  a\n  b"), t.gmtime(0).tm_year)
    rows = [[1], [2]]
    others = c.deepcopy(rows)
    others[0].append(3)
    print(rows, others)
    with tempfile.TemporaryDirectory() as folder:
        print(copied(folder, "text"))


if __name__ == "__main__":
    main()
