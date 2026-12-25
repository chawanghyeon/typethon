import json
import math
import subprocess
import sys
from collections.abc import Callable
from functools import partial

_compact = partial(json.dumps, separators=(",", ":"))


def add(a: int, b: int) -> int:
    return a + b


def twice(run: Callable[[], str]) -> str:
    return run() + run()


def apply(f: Callable[[int], int], n: int) -> int:
    return f(n)


def send(data: dict[str, int], pretty: bool) -> str:
    if pretty:
        request = partial(json.dumps, data.copy(), indent=2)
    else:
        request = partial(json.dumps, data.copy())
    return request() + twice(request)


def main() -> None:
    dump = partial(json.dumps, indent=2)
    print(dump({"a": 1}))
    print(dump({"b": 2}, indent=None), dump([1, 2], sort_keys=True))
    print(_compact({"a": [1, 2]}))
    run = partial(subprocess.run, check=True, capture_output=True, text=True)
    print(run(["echo", "hi"]).stdout)
    power = partial(math.pow, 2)
    print(power(3), power(0.5))
    echo = partial(print, "note:", file=sys.stdout, end="!\n")
    echo("one", 2)
    echo()
    print(list(map(partial(round, ndigits=1), [1.25, 2.71])))

    n = 1
    later = partial(add, n)
    n = 10
    print(later(1), n)
    print(sorted([3, 1, 2], key=partial(add, n + 1)))
    print(apply(partial(add, n * 2), 1))
    print(send({"k": 1}, True), send({"k": 2}, False))


if __name__ == "__main__":
    main()
