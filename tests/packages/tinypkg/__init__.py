import inspect
import sys
import threading
import time
import typing

print("tinypkg loads")

VERSION = "1.2"


class TinyError(Exception):
    pass


class IndexTiny(TinyError, IndexError):
    pass


class CodedError(TinyError):
    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code
        self.where = Box(code)

    def shown(self, mark="!"):
        return f"{self.message} [{self.code}]{mark}"


class Box:
    def __init__(self, n):
        self.n = n

    def plus(self, k, *, times=1):
        return Box(self.n + k * times)

    def total(self):
        return self.n

    def __repr__(self):
        return f"Box({self.n})"


class Vec:
    def __init__(self, xs):
        self.xs = list(xs)

    def __add__(self, o):
        return Vec([x + o for x in self.xs])

    def __radd__(self, o):
        return Vec([o + x for x in self.xs])

    def __matmul__(self, o):
        return sum(a * b for a, b in zip(self.xs, o.xs, strict=True))

    def __neg__(self):
        return Vec([-x for x in self.xs])

    def __getitem__(self, i):
        return [self.xs[k] for k in i] if isinstance(i, tuple) else self.xs[i]

    def __eq__(self, o):
        return Vec([x == o for x in self.xs])

    __hash__ = None

    def __lt__(self, o):
        return self.xs < o.xs

    def __contains__(self, x):
        return x in self.xs

    def __len__(self):
        return len(self.xs)

    def __repr__(self):
        return f"Vec({self.xs})"


class Guard:
    def __init__(self, name, hides):
        self.name = name
        self.hides = hides

    def __enter__(self):
        print("enter", self.name)
        return self

    def __exit__(self, kind, value, trace):
        print("exit", self.name, kind, value)
        return self.hides is not None and isinstance(value, self.hides)


def add(a, b=1):
    return a + b


def box(n):
    return Box(n)


def vec(*xs):
    return Vec(xs)


def guard(name, hides=None):
    return Guard(name, hides)


def flag():
    return True


def nothing():
    return None


def shuffle(xs):
    xs.reverse()


def rows():
    return [(1, "a"), (2, "b")]


def table():
    return {"a": 1, "b": 2}


def grid():
    return [[1, 2], [3]]


def size(d):
    return len(d)


def names(*args, **kw):
    return [str(a) for a in args] + sorted(kw)


def squares(n):
    for i in range(n):
        yield i * i


def fail(kind):
    if kind == "own":
        raise TinyError("own went wrong", 3)
    if kind == "index":
        raise IndexTiny("no such axis")
    if kind == "coded":
        raise CodedError("too much", 7)
    raise ValueError("other")


def call_back(name, *given):
    return getattr(sys.modules["mod"], name)(*given)


def keep_back(name):
    walked = call_back(name)
    return next(walked)


class Counting:
    def __init__(self):
        self.n = 0
        self.going = False

    def begin(self):
        self.going = True
        self.thread = threading.Thread(target=self.run)
        self.thread.start()

    def run(self):
        while self.going:
            self.n += 1
            time.sleep(0.001)

    def end(self):
        self.going = False
        self.thread.join()
        return self.n


COUNTING = Counting()


def apply(f, *args, **kw):
    return f(*args, **kw)


def twice(f, n):
    return f(f(n))


def in_a_thread(f, *args):
    found = []
    t = threading.Thread(target=lambda: found.append(f(*args)))
    t.start()
    t.join()
    return found[0]


def told(f):
    where = inspect.signature(f)
    notes = {name: getattr(a, "__name__", str(a)) for name, a in f.__annotations__.items()}
    return f"{f.__name__}{where} {f.__doc__!r} {notes} {f.__qualname__} {f.__module__}"


def hint(f, name):
    return repr(typing.get_type_hints(f, include_extras=True)[name])


class Mark:
    def __init__(self, text):
        self.text = text

    def __repr__(self):
        return f"Mark({self.text!r})"


class Signal:
    def __init__(self):
        self.held = []

    def connect(self, f):
        self.held.append(f)

    def disconnect(self, f):
        self.held.remove(f)

    def send(self, *args):
        return [f(*args) for f in self.held]

    def count(self):
        return len(self.held)


SIGNAL = Signal()


def same(a, b):
    return a is b


def tagged(f):
    f.tag = "yes"
    return f.tag


def caught(f):
    try:
        f()
    except Exception as e:
        return f"{type(e).__name__}: {e}"
    return "nothing"


def name_of(kind):
    return f"{kind.__module__}.{kind.__name__}"
