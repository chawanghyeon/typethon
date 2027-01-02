import inspect
import sys
import threading
import time
import typing

print("tinypkg loads")

VERSION = "1.2"
TABLE = {}
NAMES = []
MADE = None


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
    where = str(inspect.signature(f)).replace("typing.Annotated", "Annotated")
    notes = {name: getattr(a, "__name__", str(a)) for name, a in f.__annotations__.items()}
    return f"{f.__name__}{where} {inspect.getdoc(f)!r} {notes} {f.__qualname__} {f.__module__}"


def hint(f, name):
    return repr(typing.get_type_hints(f, include_extras=True)[name])


def mark_of(f, name):
    return typing.get_type_hints(f, include_extras=True)[name].__metadata__[0]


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


def linked(f):
    try:
        f()
    except Exception as e:
        return f"{type(e).__name__} {e.__cause__!r} {e.__context__!r} {e.__suppress_context__}"


def name_of(kind):
    return f"{kind.__module__}.{kind.__name__}"


class Command:
    def __init__(self, label, f, options):
        self.label = label
        self.f = f
        self.options = options

    def __call__(self, *args):
        print("run", self.label, args)
        return self.f(*args)

    def __repr__(self):
        options = [(k, f"{v.__qualname__} {v()}" if callable(v) else v) for k, v in self.options]
        return f"Command({self.label}, {options}, {told(self.f)})"


class App:
    def __init__(self, name):
        self.name = name
        self.commands = {}

    def command(self, label=None, **options):
        def take(f):
            f = f.f if isinstance(f, Command) else f
            made = self.commands[label or f.__name__] = Command(label or f.__name__, f, sorted(options.items()))
            return made

        return take

    def note(self, f):
        self.commands[f.__name__] = f
        return f

    def join(self, other):
        self.commands.update(other.commands)

    def run(self, label, *args):
        return self.commands[label](*args)

    def shown(self):
        return [repr(c) if isinstance(c, Command) else c.__name__ for c in self.commands.values()]

    def tried(self, label):
        print(label, caught(self.commands[label]))

    def homed(self):
        home = sys._getframe(1).f_globals["__name__"]
        return lambda f: self.commands.setdefault(home, f)


Broad = ValueError
Wide = Exception


class Noted:
    def __init__(self, name):
        self.name = name

    def __enter__(self):
        call_back("note", f"enter {self.name}")
        return self

    def __exit__(self, kind, value, trace):
        call_back("note", f"exit {self.name}")
        return kind is not None and issubclass(kind, Broad)


class Loud:
    def __str__(self):
        return f"loud {call_back('note', 'str')}"

    def __repr__(self):
        return f"Loud {call_back('note', 'repr')}"

    def __int__(self):
        return call_back("note", "int")

    def __float__(self):
        return call_back("note", "float") + 0.5

    def __bool__(self):
        return call_back("note", "bool") > 0


class Asked:
    def __init__(self, name):
        self.name = name

    def __bool__(self):
        print("asked", self.name)
        return False


class Asking(Guard):
    def __exit__(self, kind, value, trace):
        return Asked(self.name)


class Half:
    def __enter__(self):
        print("entered")


class Leaves:
    def __exit__(self, *given):
        print("left")


class Waits:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *given):
        return None


class Still:
    @staticmethod
    def __enter__():
        print("enter still")

    @staticmethod
    def __exit__(*given):
        print("exit still", len(given))


class Classy:
    @classmethod
    def __enter__(cls):
        print("enter", cls.__name__)

    @classmethod
    def __exit__(cls, *given):
        print("exit", cls.__name__, given[0])


class Meter:
    @property
    def width(self):
        print("width read")
        return 7

    def __getattr__(self, name):
        print("look up", name)
        if name == "turn":
            return lambda n: -n
        raise AttributeError("no such name")


def found(key):
    print("find", key)
    return {"ann": "Ann", "empty": "", "web": 8080}.get(key)
