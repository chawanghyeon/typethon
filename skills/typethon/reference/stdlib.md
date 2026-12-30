# The standard library

A missing name is an error that lists what the module has, so write ordinary code and read the message. This file holds
the limits that change how a program is written.

- A name of `contextlib` or `typethon` is imported without `as`. Names of the other standard modules may use `as`.
- A variable, function or class cannot have the name of a module or name the file imports.
- `with` takes a call: `open(...)`, a class with `__enter__` and `__exit__`, or a `@contextmanager` function,
  which may use what it gave again after its `yield`, as `conn.commit()`.

## Types and classes

- `typing`: no `cast` (write `x: T = value`, which checks an `Any`), no `overload` (`--fix` keeps the one function that runs). `assert_never(x)` only in the last `case _:` of a `match`. `NoReturn` is written on a helper that always raises or exits.
- `collections.abc`: `MutableMapping` and `MutableSequence` are bases of a class, not types: write `dict[K, V]` or `list[T]`.
  No `Hashable`, `Collection`.
- A class with `with` has `def __exit__(self: inout[Self], kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None) -> bool`.
  It reads `error` as an `except` does, and returning True swallows it. `kind` works only in `kind is None`, `issubclass(kind, X)` and
  `kind.__name__`.
- A name that starts with `_`, as `self._rows` or `def _load`, `raise X(...) from e` and `@dataclass(frozen=True)` work as in Python.
- `NamedTuple` classes have fields, methods, `__str__`, `_replace`, `_asdict` and `_fields`. One of numbers and texts is
  shared freely, without `own` or a copy. A `TypedDict` is a class whose keys are read by literal name.
- `t.index(x)` and `t.count(x)` need a tuple annotated as `tuple[int, ...]`; so does `t[i]` with a variable `i`, unless the tuple
  has up to 64 items of one type that never changes.
- A `Protocol` is a type anywhere: `shapes: list[Shape]` holds objects of every class with its methods and fields. Test the
  classes with `isinstance`, not the protocol.
- A subclass calls `super().__init__(...)`, and its methods keep the parameter and result types of the base.
- `field(...)` takes `default`, `default_factory`, `kw_only`, `compare` and `repr`. No `InitVar`, no `IntFlag`.
- A generic function uses `T = TypeVar("T")`. Its body may move, store, return, print and compare a `T` with `==`.
  Treat a `T` as a list or an object, whatever the calls pass: return a part as `-> borrow[T]`, take one to keep as `own[T]`,
  and write `copy.deepcopy(x)` to put an item in a new list or to `yield` it.

## Collections

| module | limit |
|---|---|
| `itertools` | every function except `chain` and `islice` takes a list, tuple or text, not an iterator; `chain` takes two to four inputs, or `chain.from_iterable([...])`; `product` takes two or three, or one with `repeat=2` or `repeat=3`; `groupby` gives lists; `a, b = tee(xs)` over a list; a field keeps `count()` as `self.ids: itertools.count = itertools.count(1)`, and a method that calls `next(self.ids)` takes `self: inout[Self]` |
| `functools` | `cache` and `lru_cache` go on a top-level function whose parameters are `int`, `str`, `bool`, `bytes` or tuples of them and whose result is a number, a text or a tuple of them, or on one without parameters; `partial` takes any function, kept in a name that is called or passed on later, or passed directly to `key=`, `map`, `reduce` or a `Callable[[int], str]`; in a list or a dict write a lambda; no `cached_property` |
| `collections` | annotate `d: defaultdict[str, list[int]] = defaultdict(list)`; `ChainMap(a, b)` takes the dicts away from their names, and `cm.new_child()` and `cm.parents` take `cm`: write `scope = scope.parents`; no `namedtuple` |
| `heapq`, `bisect` | objects need `__lt__`; tuples such as `(cost, name)` work |
| `fractions` | `Fraction` combines and compares with `int` and `float`; `sum(xs, Fraction(0))` needs its start; the exponent of `**` is an `int` or a `float`; its two numbers are 64-bit `int`s; an extension module takes and returns Python's own `Fraction` |
| `statistics` | takes any iterable of numbers; `mean`, `median` and `variance` of `int`s are refused, as CPython gives an `int` where the answer is whole: write `[float(x) for x in xs]` |
| `operator` | `itemgetter` and `attrgetter` only in a call, as `key=itemgetter(1)` |

```python
import heapq
from collections import defaultdict


def main() -> None:
    groups: defaultdict[str, list[int]] = defaultdict(list)
    for i, word in enumerate(["ink", "pen", "ink"]):
        groups[word].append(i)
    for word, places in groups.items():
        print(word, places)
    heap: list[tuple[int, str]] = []
    heapq.heappush(heap, (3, "c"))
    heapq.heappush(heap, (1, "a"))
    print(heapq.heappop(heap))


if __name__ == "__main__":
    main()
```

## Numbers and text

- `float` arithmetic never raises: `1.0 / 0.0` is `inf` and `math.sqrt(-1.0)` is `nan`. `1 // 0` raises.
- `math.prod` of floats needs `start=1.0`, and `sum` of `Decimal` needs `Decimal(0)`. `Decimal` does not mix with `float`.
  `decimal` has `Decimal`, the `ROUND_...` names, `getcontext`, `setcontext`, `localcontext` and `Context`, with `prec` and `rounding` only.
- `x in floats` is rejected for a `float` x. Compare in a loop, or use `math.isclose`.
- A `struct` format is a literal or a text constant of the module or a class (`self.LAYOUT`). A `str.format` or `%` template may be a variable; `{0.name}` and `{0[key]}` work only in
  one written at the call. Prefer f-strings. `"%(name)s" % d` and
  `"{name}".format(**d)` read a dict held in a variable.
- `re`: test a match with `is not None`. With a literal pattern, a group that always takes part is a `str`. A group that
  may be missing, any group of a pattern built at run time, and any group of a `re.Match` parameter is `str | None`.
  Test the group of a literal pattern, `if m[2]:`, and `m[2]` is a `str` there. Keep any other in a variable and test that.
  A `bytes` pattern is a literal.
- The methods of a `set` take any iterable of its item type. `isdisjoint` and `issuperset` stop early, so for the
  iterator of a generator function write `all(x not in s for x in it)` or `all(x in s for x in it)`.
- A `set` of `str` prints in an order that changes from run to run, as in CPython. Print `sorted(s)`.
- A `bytearray` is changed as a `list[int]` is: a function that changes one takes `inout[bytearray]`. Libraries read one in
  place of `bytes`; give a function of your own `bytes(buf)`.
- `hash(x)` takes a number, a text, `bytes` or a tuple of them. For the same number in every run, use `hashlib` or `zlib.crc32`.
- `random` gives CPython's numbers after `random.seed(int)` and from `Random(7)`. Weights of `choices` are floats. No `SystemRandom`: use `secrets`.

## JSON

`json.dumps`, `json.loads`, `json.load(f)` and `json.dump(x, f)`. `json.JSONDecodeError` has `msg`, `lineno`, `colno` and `pos`, and no `doc`.

```python
import json
from typing import Any


def main() -> None:
    data: Any = json.loads('{"name": "pen", "tags": ["a"], "price": 1.5}')
    name: str = data["name"]
    tags: list[str] = data["tags"]
    price: float = data["price"]
    print(name, tags, price * 2)
    out: dict[str, Any] = {"name": name, "count": len(tags)}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
```

- `data["k"]`, `len`, `in`, `get`, `==`, `print` and `isinstance(data, dict)` work on an `Any`, and slices, unpacking, format
  specs, `int(data["n"])` and `str(data["n"])`. Arithmetic and the methods of a text do not: write `name: str = data["name"]` first.
  After `isinstance(x, (int, float))`, `x < 3` works on an `Any`; to compute, write `float(x)`.
- `isinstance(x, datetime)`, `Decimal`, `UUID`, `Path` or an enum is true only for a value of `asdict(obj)`. A parameter that is
  given a `datetime` itself is a union, `x: datetime | str`, not `Any`.
- Change an `Any` where it is stored: `data["a"]["tags"].append("x")`, `data["rows"][i]["seen"] = True`. A name given to a part
  of it is a copy: `part = data["a"]`, then `part["k"] = 1`, is an error.
- A `set`, a date, `bytes`, `Decimal`, `UUID` or `Path` does not go into an `Any`: write `str(x)` or `sorted(s)`.
- `json.dumps` and `json.dump` take a dict with `int`, `bool` or `None` keys and a `TypedDict`. `rows: list[Row] = json.load(f)`
  reads a `TypedDict` and raises `ValueError` for a missing key, an unknown key or a value of another type.
- `asdict(x)` keeps an enum, a date, `Decimal`, `UUID`, `Path` or tuple as it is: write `json.dumps(asdict(x), default=str)`, or
  `d["kind"] = x.kind.value` before `json.dumps(d)`. A `set` or `bytes` field is refused: write the dict out.
- An `Any` that holds an object can be returned from a route, but reading, printing or dumping it raises `TypeError`.
- `indent=` of `json.dumps` is an `int` or None, and `separators=` is written out, or picked by an `if` expression; with the same test in `indent=` the two go together. `default=` is `str` or the name of a function, not a lambda.
- `json.loads(text, object_pairs_hook=unique, parse_constant=refuse)` takes functions of the program:
  `def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]` and `def refuse(text: str) -> Any`. `object_hook=` gets a
  `dict[str, Any]`, written `own[dict[str, Any]]` when the hook returns it. For exact numbers give `parse_float=str`, not `Decimal`.
- For a larger shape use a pydantic model and `Model.model_validate_json(text)`, which also takes `bytes`.

## Files

- `open` takes a literal mode, also with `+`, or a variable the function gives literal modes only. Text is UTF-8 unless
  `encoding=` names utf-8-sig,
  utf-16, cp1252, latin-1 or ascii; `Path.read_text` and `write_text` take the same. `errors=` is
  `strict`, `ignore`, `replace` or `backslashreplace`.
- A function that reads or writes a file it is given takes `out: inout[TextIO]` or `src: inout[BinaryIO]`, with the names
  from `typing`. An open file, `sys.stdout`, `io.StringIO()` and `io.BytesIO()` all fit. A class that keeps one takes
  `own[TextIO]`.
- `Path` is not `str`: pass `Path(text)` where a `Path` is expected and `str(path)` where a `str` is, and compare
  `str(path)` with a text. A parameter of type `str | Path` or `str | os.PathLike[str]` takes both: start with
  `path = Path(path)`, without a test of `isinstance` or `type`. `iterdir` and `glob` give lists.
- A `csv` writer is made over a file that a variable or a field holds, and is not passed on: pass the file. Options are keywords.
  Give `csv.DictReader` a `restval=""` where a row may be short: without it such a row raises `csv.Error`, and so does a long one.
- `os.environ[key] = value`, `del`, `setdefault`, `pop` and `update` change the environment of a program. An extension
  module only reads it. `os.walk` and `os.scandir` are called in the `for` that reads them. `posixpath` is `os.path`.
- `urlencode` takes `quote_via=quote`. `calendar.timegm` takes a `struct_time`.
- `stat` has the mode constants, `S_ISDIR` and the others, `S_IMODE`, `S_IFMT` and `filemode`.
- `tempfile` has `TemporaryDirectory`, `NamedTemporaryFile`, `TemporaryFile`, `mkdtemp` and `gettempdir`.
- `configparser`: write with `cfg.set(section, key, value)`, not `cfg["a"]["x"] = ...`.
- `tomllib`: `load` takes a file opened with `"rb"`. Dates are texts.
- `shlex.shlex` reads a text, not a file. `html.parser.HTMLParser` is a base class: a handler that changes the parser is
  `def handle_data(self: inout[Self], data: str) -> None`, and its fields are set in `__init__` after `super().__init__()`.
- `ast.literal_eval(text)` gives an `Any`, or enters a typed variable as `json.loads` does.
- `http.HTTPStatus`, `http.client.responses`, `HTTPResponse`, `HTTPMessage` and the exceptions of `http.client` are there,
  an answer has `status`, `reason`, `headers`, `url`, `read`, `readline`, `getheader`, `getheaders` and a loop over its lines,
  and `HTTPConnection` and `HTTPSConnection` with `request`, `getresponse` and `close`. In an `async def` use `httpx.AsyncClient`, as a request here holds up every other task.
- `http.server` has `HTTPServer`, `BaseHTTPRequestHandler` and `SimpleHTTPRequestHandler`, one request at a time.
- `email` writes messages and does not read them: `EmailMessage` and the `email.mime` classes, all of the type
  `email.message.Message`. Read a part with `msg.get_payload(0)`. A date in a header is `format_datetime(d)`.
- `smtplib`: `SMTP` and `SMTP_SSL`, in a `with`. Check the server with `starttls(context=ssl.create_default_context())`;
  `ssl` has that context, `_create_unverified_context()`, and `check_hostname`, `verify_mode` and `wrap_socket` of a
  connected socket, which gives a `socket.socket`.
- A call of `socket.socket` that waits holds up every other task of an `async def`: use `asyncio.open_connection` there. A field is `sock: socket.socket | None`. There is no
  `makefile`, `recv_into` or `select`, and an address is `(host, port)` of `AF_INET`. `getaddrinfo` names its family:
  `socket.getaddrinfo(host, port, socket.AF_INET)`. `create_connection`, `create_server`, `gethostbyaddr`,
  `gethostbyname_ex`, `getfqdn` and the errors `herror`, `gaierror` and `timeout` are there. `setdefaulttimeout` holds for
  sockets, `http.client`, `urlopen`, `smtplib` and `http.server`, not for `requests` or `httpx`.
- `urllib.robotparser`: `RobotFileParser` with `read`, `parse`, `can_fetch`, `crawl_delay`, `request_rate` and `site_maps`.
- `zipfile`: open an archive in a `with`, and add members with `write` or `writestr`.
- `xml.etree.ElementTree`: `for item in root.findall("item")` may change `item`. After `part = root.find("part")` write
  `assert part is not None`. An element has one parent: `other.append(copy.deepcopy(item))`. No `iterparse` or `QName`.
- `locale.setlocale` changes nothing typethon prints. `inspect` has `cleandoc` only.
- `gzip.open(path, "rt")` and `gzip.GzipFile(fileobj=buffer)` read only, as UTF-8 for text. Write with `f.write(gzip.compress(data))`.
- `tarfile`: plain and gzip archives, opened in a `with`. A `filter=` of `add` is
  `def f(info: own[tarfile.TarInfo]) -> tarfile.TarInfo | None`, and that of `extractall` is a text such as `"data"`.

## sqlite3

A row takes the type of the variable that receives it. A column of another type raises `sqlite3.DataError`. Without a type a row is
an `Any`, as in `for row in cur.fetchall(): print(row[0])` or `for name, score in db.execute(...)`, and a `bytes` column raises `sqlite3.DataError`.

```python
import sqlite3


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
    conn.execute("INSERT INTO people (name) VALUES (?)", ("ann",))
    conn.commit()
    rows: list[tuple[int, str]] = conn.execute("SELECT id, name FROM people ORDER BY id").fetchall()
    first: tuple[str] | None = conn.execute("SELECT name FROM people WHERE id = ?", (1,)).fetchone()
    print(rows, first)
    conn.close()


if __name__ == "__main__":
    main()
```

`assert cur.lastrowid is not None` makes `cur.lastrowid` an `int`. `for row in cur` works, each row an `Any`. With `conn.row_factory = sqlite3.Row` every row of the program is a `sqlite3.Row`:
`row["name"]` and `dict(row)` work, `fetchone()` is tested for `None` first, and no row is read as a typed tuple. No other
`row_factory`. Parameters with `None` come from a typed variable:
`row: tuple[str, float | None] = ("ann", None)`. Values of several types are a `list[Any]`, `tuple[Any, ...]` or `dict[str, Any]`.

## Programs

- `importlib.metadata`: `version("NAME")` and `PackageNotFoundError`, read when the program is compiled. `__file__` is the
  path of the source file and `__name__` its module name, in programs only.
- `dotenv` (python-dotenv): `load_dotenv`, `dotenv_values` and `find_dotenv`. No `stream=`, `get_key` or `set_key`.
- `argparse`: names, types and choices are literals or module constants (`sorted(SET)` for a set); helpers, nested ones too,
  loops over literals, tables of constants and `subparsers.choices`, an `if` over constants, a parser passed as
  `parser: argparse.ArgumentParser`, `getattr(args, name)` in a loop over names written out, `parents=`, `default=argparse.SUPPRESS` and `parse_known_args` work. Help texts
  and `prog=` may be worked out at run time. `args = parser.parse_args()` has typed fields; pass it as `args: argparse.Namespace`. An option
  without a default is `T | None`. One whose `choices` are values of a `Literal[...]` may be passed to a parameter annotated so. A subclass of `ArgumentParser` may define `error`. No `FileType`, `REMAINDER` or own action class.
- `sys.argv` is read-only: `args = list(sys.argv)`.
- `logging`: write `logger = logging.getLogger(__name__)` at module level. In an extension module the name is a literal.
  Handlers are `StreamHandler`, `FileHandler`, `NullHandler` and `RotatingFileHandler`. No filters, `extra` or handler
  classes of your own: subclass `Formatter`. `isinstance(h, logging.FileHandler)`, `h.level` and `h.baseFilename` work; hand a formatter
  on with `copy.deepcopy(h.formatter)`.
- `subprocess`: `errors=` works in `run` and `check_output` only. `text=` is a literal, and a field that holds a
  `Popen(..., text=True)` is typed `subprocess.Popen[str]`. Output that is not captured is empty, not `None`. No
  `executable=`, and `Popen` takes no `preexec_fn`; call `p.stdin.flush()` where the
  program must read what was written.
- `signal.signal` takes `SIG_IGN` or `SIG_DFL`. For a handler use `asyncio.get_running_loop().add_signal_handler(...)`.
- `warnings.warn` and its filters take a category written out and `stacklevel` 1 or 2. `atexit.register(f, x)` is a
  statement or a decorator. A `ContextVar` holds a number, a text or a tuple of them.
- An uncaught exception prints a traceback to stderr, as CPython does but without the source lines, with exit code 101.
  A server logs the same traceback for a route that raises, and so does a task whose exception nothing reads.

## asyncio and network

- `async with asyncio.TaskGroup() as tg:` and `t.result()` work. `await asyncio.gather(*tasks, return_exceptions=True)` works as a
  statement, which only waits. Its results cannot be read. No `wait`, `shield`, `as_completed`, `to_thread` or `PriorityQueue`. Await each
  task in a `try`, or let each task put its result in an `asyncio.Queue`.
- `gather` of different result types is unpacked at once: `a, b = await asyncio.gather(f(), g())`. It also takes tasks that
  variables hold: `await asyncio.gather(ann, bob)`.
- Standard input as a stream: `reader = asyncio.StreamReader()`, then
  `await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), sys.stdin)`. No `connect_write_pipe`.
- A queue is annotated with its item type: `q: asyncio.Queue[int] = asyncio.Queue()`.
- `httpx`, `httpx2`, `requests` and `urllib.request` read an answer whole. A program imports `httpx` or `httpx2`, not both. Sessions keep `headers`, `cookies`, `params` and `auth`.
  `auth=` takes a pair, `httpx.BasicAuth`, `httpx.DigestAuth`, `HTTPDigestAuth` or a class that extends `requests.auth.AuthBase`. No `httpx.Auth`.
  `files=` takes a dict or a list of pairs whose files are `bytes`, `open(path, "rb")` or `(name, content[, type])`. `proxies=`,
  `proxy=` and the `HTTP_PROXY` variables work over an `http://` proxy. No `requests.adapters` or `AsyncClient.stream`.
- Turn certificate checks off with `verify=False`, or with `context=` of `urlopen`. Never drop the setting while porting. `verify="ca.pem"` is refused.
- `reason` of a `URLError` is always a text here, and never the `OSError` that CPython often keeps there: `"timed out" in e.reason`.
- Refuse redirects in `urllib.request` with `build_opener(NoRedirect)`, where `NoRedirect(HTTPRedirectHandler)` overrides
  `redirect_request(self, req: Request, fp: HTTPResponse, code: int, msg: str, headers: HTTPMessage, newurl: str) -> Request | None`
  and returns `None`; then `open` raises the `HTTPError`. Other methods of a handler are refused.
- `jwt` and `jose` sign with HS256, HS384 and HS512. `passlib` hashes with bcrypt.
- `sqlmodel` opens SQLite files. A changed object is given to `session.add` again. No `Relationship`, `echo=True`, joins or
  `group_by`. `query = query.where(...)` in an `if` or a loop builds a query step by step.
