import argparse
import base64
import hashlib
import json
import random
import re
import sqlite3
from typing import TypedDict


class Pair(TypedDict):
    a: int


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("x")
    args = parser.parse_args(7)
    print(args.x, json.loads(2.5), re.compile("a" + args.x, 2.5), re.search("a", [1.5]))
    m: Pair = {"a": 1}
    m.update("zz")
    print(base64.b64decode([1.5]))
    print(hashlib.new("SHA256", b"abc").nope, random.Random(9, None))
    conn = sqlite3.connect(":memory:")
    print(conn.execute("select 1").nope, conn.nope())
    print(re.sub("a", 3, "b"), re.compile("a").nope, re.compile("a").match(4))


if __name__ == "__main__":
    main()
