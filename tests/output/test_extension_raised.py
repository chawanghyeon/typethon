from pathlib import Path

import pytest
from support.native import both, build_extension, run_importing
from support.sanitized_module import sanitized_lines

SEEN = ("errno", "strerror", "filename", "filename2", "msg", "doc", "pos", "encoding", "object", "start", "reason")
SHOWN = """def show(call, *given):
    try:
        print("gave", call(*given))
    except BaseException as e:
        shown = [f"{type(arg).__name__} {arg!r}" for arg in e.args]
        fields = {name: getattr(e, name) for name in SEEN if hasattr(e, name)}
        print(type(e).__module__, type(e).__name__, shown, str(e), repr(e), fields)
        return e


def throws(e):
    def thrown():
        raise e

    return thrown
"""

KEYS = """import json
from datetime import date
from decimal import Decimal
from pathlib import Path


def by_date(day: date) -> int:
    d = {date(2024, 1, 2): 1}
    return d[day]


def by_decimal(n: Decimal) -> int:
    d = {Decimal(1): 1}
    return d[n]


def by_pair(n: int) -> int:
    d = {(1, "a"): 1}
    return d[(n, "b'c")]


def by_day_pair(n: int) -> int:
    d = {(1, date(2024, 1, 1)): 1}
    return d[(n, date(2025, 1, 1))]


def by_path(n: Path) -> int:
    d = {Path("a"): 1}
    return d[n]


def by_maybe(n: int | None) -> int:
    d: dict[int | None, int] = {1: 1}
    return d[n]


def by_either(n: int | str) -> int:
    d: dict[int | str, int] = {1: 1}
    return d[n]


def by_bytes(n: bytes) -> int:
    d = {b"a": 1}
    return d[n]


def by_set(n: frozenset[int]) -> int:
    d = {frozenset([1]): 1}
    return d[n]


def read(p: str) -> str:
    with open(p) as f:
        return f.read()


def moved(a: str, b: str) -> None:
    Path(a).rename(b)


def number(s: str) -> int:
    return int(s)


def load(s: str) -> list[int]:
    x: list[int] = json.loads(s)
    return x


def decode(b: bytes) -> str:
    return b.decode()


def encode(s: str) -> bytes:
    return s.encode("ascii")


def quot(a: Decimal, b: Decimal) -> Decimal:
    return a / b
"""

KEY_CALLS = f"""from datetime import date
from decimal import Decimal
from pathlib import Path

import mod

SEEN = {SEEN}


{SHOWN}

show(mod.by_date, date(2023, 1, 1))
show(mod.by_decimal, Decimal("1.50"))
show(mod.by_pair, 3)
show(mod.by_day_pair, 3)
show(mod.by_path, Path("zz/y"))
show(mod.by_maybe, None)
show(mod.by_maybe, 4)
show(mod.by_either, "x")
show(mod.by_either, 4)
show(mod.by_bytes, b"\\xff'")
show(mod.by_set, frozenset([4]))
show(mod.read, "/nonexistent/é")
show(mod.read, "/")
show(mod.moved, "/nonexistent/a", "/nonexistent/b")
show(mod.load, "[1,\\n é]")
show(mod.load, "\\ufeff[]")
show(mod.load, "")
show(mod.decode, b"ab\\xff\\xfe")
show(mod.encode, "abéü")
show(mod.quot, Decimal(1), Decimal(0))
show(mod.quot, Decimal(0), Decimal(0))
"""


def test_an_exception_of_the_runtime_brings_the_arguments_cpython_gives_it(tmp_path: Path) -> None:
    got, want = both(tmp_path, KEYS, KEY_CALLS)
    assert got == want


ENUM_KEY = """from enum import Enum


class Color(Enum):
    RED = "r"
    BLUE = "b"


def number(name: str) -> int:
    return {Color.RED: 1}[Color(name)]
"""

ENUM_KEY_CALLS = """import pickle

import mod

try:
    mod.number("b")
except KeyError as e:
    print(str(e), repr(e), pickle.loads(pickle.dumps(e)))
"""


def test_a_missing_key_that_stays_inside_the_module_is_shown_as_cpython_shows_it(tmp_path: Path) -> None:
    build_extension(ENUM_KEY, tmp_path)
    got = run_importing(ENUM_KEY_CALLS, tmp_path)
    assert (got.stdout, got.stderr) == ("""<Color.BLUE: 'b'> KeyError(<Color.BLUE: 'b'>) "<Color.BLUE: 'b'>"\n""", "")


LIBRARIES = """import asyncio
import base64
import binascii
import csv
import gzip
import http.client
import ipaddress
import re
import smtplib
import socket
import ssl
import statistics
import struct
import tomllib
import xml.etree.ElementTree as ET
import zlib
from collections.abc import Callable
from zoneinfo import ZoneInfo


def by(n: int) -> None:
    if n == 0:
        base64.b64decode("abc")
    elif n == 1:
        binascii.unhexlify("zz")
    elif n == 2:
        raise csv.Error("c")
    elif n == 3:
        gzip.decompress(b"nope nope nope")
    elif n == 4:
        ipaddress.IPv4Address("1.2.3")
    elif n == 5:
        statistics.mean([1.0][1:])
    elif n == 6:
        struct.unpack("<i", b"a")
    elif n == 7:
        tomllib.loads("a = ")
    elif n == 8:
        ET.fromstring("<a><b></a>")
    elif n == 9:
        zlib.decompress(b"nope")
    elif n == 10:
        ZoneInfo("No/Where")
    elif n == 11:
        raise asyncio.CancelledError
    elif n == 12:
        raise asyncio.QueueFull
    elif n == 13:
        raise http.client.HTTPException("h")
    elif n == 14:
        raise smtplib.SMTPResponseException(5, b"x")
    elif n == 15:
        raise ssl.SSLError("bad")
    elif n == 16:
        ipaddress.IPv4Network("1.2.3.4/8")
    elif n == 17:
        raise SyntaxError("s")
    elif n == 18:
        raise UserWarning("w")
    elif n == 19:
        raise ExceptionGroup("g", [ValueError("a"), asyncio.TimeoutError()])
    elif n == 20:
        socket.create_connection(("127.0.0.1", 1), 1)
    elif n == 21:
        raise TimeoutError
    elif n == 22:
        raise http.client.IncompleteRead(b"ab", 3)
    elif n == 23:
        raise smtplib.SMTPRecipientsRefused({"a": (5, b"x")})


def pattern(p: str) -> bool:
    return re.match(p, "x") is not None


def catches(f: Callable[[], None]) -> str:
    try:
        f()
    except asyncio.CancelledError:
        return "cancelled"
    except asyncio.QueueFull:
        return "full"
    except re.error as e:
        return f"re {e}"
    except binascii.Error as e:
        return f"binascii {e}"
    except zlib.error as e:
        return f"zlib {e}"
    except ET.ParseError as e:
        return f"parse {e} {e.code} {e.position}"
    except SyntaxError as e:
        return f"syntax {e}"
    except UserWarning as e:
        return f"warning {e}"
    except UnicodeDecodeError as e:
        return f"decode {e}"
    except OSError as e:
        return f"os {e} {e.errno}"
    return "none"
"""

LIBRARY_CALLS = f"""import mod

SEEN = ("code", "position", "smtp_code", "smtp_error", "pos", "lineno", "pattern")


{SHOWN}

raised = [show(mod.by, n) for n in range(24)] + [show(mod.pattern, "(")]
for e in raised:
    show(mod.catches, throws(e))
show(mod.catches, throws(FileNotFoundError(2, "no", b"bytes")))
"""


def test_an_exception_of_a_library_is_the_class_cpython_raises(tmp_path: Path) -> None:
    got, want = both(tmp_path, LIBRARIES, LIBRARY_CALLS)
    assert got == want


FIELDS = """import configparser
import subprocess
import tarfile
import zipfile
from collections.abc import Callable


class Oops(configparser.Error):
    pass


def zipped(p: str) -> int:
    with zipfile.ZipFile(p) as z:
        return len(z.namelist())


def tarred(p: str) -> int:
    with tarfile.open(p) as z:
        return len(z.getnames())


def config(text: str) -> str:
    c = configparser.ConfigParser()
    c.read_string(text)
    return c["a"]["b"]


def missing(text: str) -> str:
    c = configparser.ConfigParser()
    c.read_string(text)
    return c.get("a", "b")


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def oops() -> None:
    raise Oops("o")


def catches(f: Callable[[], None]) -> str:
    try:
        f()
    except Oops as e:
        return f"oops {e}"
    except zipfile.BadZipFile as e:
        return f"zip {e}"
    except subprocess.CalledProcessError as e:
        return f"called {e.returncode} {e.cmd}"
    except configparser.NoOptionError as e:
        return f"option {e.option} {e}"
    except configparser.Error as e:
        return f"configuration {e}"
    return "none"
"""

FIELD_CALLS = f"""import configparser
import subprocess
import tarfile
import zipfile
from pathlib import Path

import mod

SEEN = ("returncode", "cmd", "option", "section", "message")


{SHOWN}

Path("broken").write_text("nope")
raised = [show(mod.zipped, "broken"), show(mod.missing, "[a]"), show(mod.run, ["false"]), show(mod.oops)]
raised += [configparser.NoSectionError("q"), zipfile.BadZipFile("own"), zipfile.BadZipFile(), mod.Oops("mine")]
raised += [subprocess.CalledProcessError(3, ["a"]), subprocess.CalledProcessError(4, ["b"], "out", "err")]
for e in raised:
    show(mod.catches, throws(e))
for call, name in ((mod.tarred, "broken"), (mod.config, "x")):
    try:
        call(name)
    except (tarfile.ReadError, configparser.MissingSectionHeaderError) as e:
        print(type(e), str(e))
Path("broken").unlink()
"""


def test_the_fields_of_a_library_exception_cross_both_ways(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    got, want = both(tmp_path, FIELDS, FIELD_CALLS)
    assert got == want


STUBBED = """import configparser
import json


class A(configparser.Error):
    pass


class B(json.JSONDecodeError):
    pass
"""


def test_a_stub_names_the_library_class_an_exception_extends(tmp_path: Path) -> None:
    build_extension(STUBBED, tmp_path)
    stub = (tmp_path / "mod.pyi").read_text()
    assert [line for line in stub.splitlines() if line.startswith(("import", "class"))] == [
        "import configparser",
        "import json",
        "class B(json.JSONDecodeError): ...",
        "class A(configparser.Error):",
    ]


TWO_KINDS = """class ShopError(Exception):
    pass


class Missing(ShopError, KeyError):
    pass


class Refused(ShopError, PermissionError):
    def __init__(self, message: str, who: str) -> None:
        super().__init__(message)
        self.who: str = who


def fail(n: int) -> None:
    if n == 0:
        raise Missing("apple")
    raise Refused("not you", "ann")
"""

CAUGHT_TWICE = """import mod

for n in range(2):
    for kind in (mod.ShopError, LookupError, OSError):
        try:
            mod.fail(n)
        except kind as e:
            print(n, kind.__name__, type(e).__name__, str(e), e.args, getattr(e, "who", None))
        except Exception as e:
            print(n, kind.__name__, "passed by", type(e).__name__)
print([[base.__name__ for base in cls.__bases__] for cls in (mod.Missing, mod.Refused)])
"""


def test_an_exception_of_two_kinds_is_caught_as_each_in_python(tmp_path: Path) -> None:
    got, want = both(tmp_path, TWO_KINDS, CAUGHT_TWICE)
    assert got == want
    assert "class Missing(ShopError, KeyError)" in (tmp_path / "compiled" / "mod.pyi").read_text()


LINKS = """from collections.abc import Callable


def noted(f: Callable[[], None]) -> None:
    try:
        f()
    except ValueError as e:
        e.add_note("in run")
        raise


def caused(f: Callable[[], None]) -> None:
    try:
        f()
    except ValueError as e:
        raise e from KeyError("why")


def silent(f: Callable[[], None]) -> None:
    try:
        f()
    except ValueError as e:
        raise e from None


def nested(f: Callable[[], None]) -> None:
    try:
        raise TypeError("first")
    except TypeError:
        f()


def notes(f: Callable[[], None]) -> list[str]:
    try:
        f()
    except ValueError as e:
        return e.__notes__
    return []


def cause(f: Callable[[], None]) -> str:
    try:
        f()
    except ValueError as e:
        return f"{e.__cause__!r} {e.__context__!r} {e.__suppress_context__}"
    return ""


def split(f: Callable[[], None]) -> None:
    try:
        f()
    except* ValueError as g:
        print("value", len(g.exceptions))
"""

LINK_CALLS = """import sys
import traceback

import mod


def show(call, *given):
    try:
        print("gave", call(*given))
    except AttributeError as e:
        print("AttributeError", e, repr(e.__context__))
    except BaseException as e:
        traceback.print_exception(e, file=sys.stdout, limit=0)
        print(getattr(e, "__notes__", None), repr(e.__cause__), repr(e.__context__), e.__suppress_context__)


def plain():
    raise ValueError("x")


def noted():
    e = ValueError("x")
    e.add_note("host")
    raise e


def linked():
    try:
        raise KeyError("k")
    except KeyError as k:
        raise ValueError("y") from k


class Own(ExceptionGroup):
    def derive(self, parts):
        return Own(self.message, parts)


def group():
    raise ExceptionGroup("g", [ValueError(1), TypeError("t"), KeyError("z")])


def own_group():
    e = Own("g", [ValueError(1), TypeError("t")])
    e.add_note("gn")
    raise e


for call in (mod.noted, mod.caused, mod.silent, mod.nested, mod.notes, mod.cause):
    for given in (plain, noted, linked):
        show(call, given)
show(mod.split, group)
show(mod.split, own_group)
"""


def test_what_a_module_adds_to_a_python_exception_stands_on_the_object(tmp_path: Path) -> None:
    got, want = both(tmp_path, LINKS, LINK_CALLS)
    assert got == want


HELD = """import re
from collections.abc import Callable
from typing import Self


class _Held(Exception):
    def __init__(self, n: int) -> None:
        super().__init__("held")
        self.n: int = n
        self.found: re.Pattern = re.compile("a+")

    def fits(self: Self, text: str) -> bool:
        return self.found.match(text) is not None


def fail(n: int) -> None:
    raise _Held(n)


def caught(f: Callable[[], None]) -> str:
    try:
        f()
    except _Held as e:
        return f"held {e.n} {e.fits('aa')} {e.fits('b')}"
    return "none"
"""

HELD_CALLS = """import mod


def through(call):
    try:
        return mod.caught(call)
    except Exception as e:
        return f"{type(e).__name__} {e}"


def kept():
    raise saved


print(through(lambda: mod.fail(3)))
try:
    mod.fail(4)
except Exception as e:
    saved = e
print(through(kept), saved.n)
saved.n = 9
print(through(kept))
saved.n = "x"
print(through(kept))
saved = type(saved)(5)
print(through(kept))
"""


def test_an_exception_comes_back_with_the_field_that_stayed_inside(tmp_path: Path) -> None:
    lines = sanitized_lines(HELD, HELD_CALLS, tmp_path)
    assert lines == [
        "held 3 True False",
        "held 4 True False 4",
        "held 9 True False",
        "TypeError _Held.n must be int, not str",
        "TypeError _Held has a field that Python cannot give, so the module takes back only one it raised itself",
    ]


TWO_CLASSES = """from collections.abc import Callable


class Plain(Exception):
    pass


class Coded(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"code {code}")
        self.code: int = code


def coded(f: Callable[[], None]) -> str:
    try:
        f()
    except Coded as e:
        return f"coded {e.code}"
    return "none"


def first(f: Callable[[], None]) -> str:
    try:
        f()
    except Plain as e:
        return f"plain {e}"
    except Coded as e:
        return f"coded {e.code}"
    return "none"


def again(f: Callable[[], None]) -> str:
    try:
        try:
            f()
        except Plain:
            raise
    except Coded as e:
        return f"coded {e.code}"
    return "none"


def asked(f: Callable[[], None]) -> str:
    try:
        f()
    except Exception as e:
        if isinstance(e, Coded):
            return f"asked {e.code} {e}"
        return f"other {e}"
    return "none"


def passing(f: Callable[[], None]) -> None:
    try:
        f()
    finally:
        print("ended")
"""

RAISES = """import mod


def throws(e):
    def thrown():
        raise e

    return thrown


def through(call, e):
    try:
        print(type(e).__name__, call.__name__, call(throws(e)))
    except Exception as got:
        print(type(got).__name__, got is e, got.__context__ is e, got)


"""

TWO_CLASSES_CALLS = f"""{RAISES}class PlainFirst(mod.Plain, mod.Coded):
    def __init__(self, code):
        mod.Coded.__init__(self, code)


class CodedFirst(mod.Coded, mod.Plain):
    pass


class Outside(ValueError, mod.Coded):
    def __init__(self, code):
        mod.Coded.__init__(self, code)


for made in (PlainFirst, CodedFirst, Outside):
    for call in (mod.coded, mod.first, mod.again, mod.asked, mod.passing):
        through(call, made(8))
"""

BARE_CALLS = f"""{RAISES}class Bare(mod.Coded):
    def __init__(self):
        self.why = "bare"


for call in (mod.passing, mod.coded):
    through(call, Bare())
"""


def test_a_python_exception_of_two_classes_is_caught_as_each_in_the_module(tmp_path: Path) -> None:
    lines = sanitized_lines(TWO_CLASSES, TWO_CLASSES_CALLS, tmp_path)
    got, want = both(tmp_path, TWO_CLASSES, TWO_CLASSES_CALLS)
    assert got == want and "\n".join(lines) == want.rstrip()


def test_the_fields_of_an_exception_are_asked_for_where_a_handler_names_its_class(tmp_path: Path) -> None:
    assert sanitized_lines(TWO_CLASSES, BARE_CALLS, tmp_path) == [
        "ended",
        "Bare True False ",
        "AttributeError False True 'Bare' object has no attribute 'code'",
    ]


QUIET = """import contextlib
import io

with contextlib.redirect_stdout(io.StringIO()):
    exec({!r}, {{}})
print("done")
"""


def test_the_objects_of_an_exception_are_freed_once(tmp_path: Path) -> None:
    programs = ((KEYS, KEY_CALLS), (LIBRARIES, LIBRARY_CALLS), (LINKS, LINK_CALLS))
    for n, (module, caller) in enumerate(programs):
        assert sanitized_lines(module, QUIET.format(caller), tmp_path / str(n)) == ["done"]


RINGS = """from collections.abc import Callable, Iterator


def one(n: int) -> Iterator[int]:
    try:
        yield n
    except ValueError:
        try:
            raise OSError("second")
        except OSError:
            yield -1


def in_handler(f: Callable[[], None]) -> str:
    try:
        raise KeyError("k")
    except KeyError:
        try:
            f()
        except ValueError as e:
            return str(e)
    return ""


def twice(f: Callable[[], None]) -> None:
    try:
        f()
    except Exception:
        try:
            f()
        except Exception:
            f()


def wrapped(f: Callable[[], None]) -> None:
    try:
        f()
    except Exception as e:
        raise RuntimeError("w") from e
"""

RINGS_CALLS = """from itertools import count
from mod import in_handler, one, twice, wrapped


def chain(call, *given):
    try:
        call(*given)
    except BaseException as e:
        met = []
        while e is not None and len(met) < 8:
            met.append(e)
            e = e.__context__
        print([(repr(x), met.index(x)) for x in met])


def raising(*errors):
    left = iter(errors)

    def f():
        raise next(left)

    return f


def linked(n):
    e = ValueError(0)
    for i in range(n):
        x = ValueError(i + 1)
        x.__cause__ = x.__context__ = e
        e = x
    return e


v1 = ValueError("v1")
g = one(1)
next(g)
g.throw(v1)
chain(g.throw, KeyError("v2"))
print(in_handler(raising(v1)))
a, b = ValueError("a"), KeyError("b")
chain(twice, raising(a, b, a))
chain(twice, raising(a, b, a))
round = [ValueError(i) for i in range(3)]
for i in range(3):
    round[i].__context__ = round[(i + 1) % 3]
print(in_handler(raising(round[0])))
chain(twice, raising(round[0], KeyError("x"), round[1]))
chain(wrapped, raising(round[1]))
print(in_handler(raising(linked(40))))
chain(wrapped, raising(linked(40)))
chain(twice, raising(linked(40), linked(30), linked(20)))
"""


def test_a_chain_of_exceptions_that_ends_in_itself_or_shares_its_links_is_read_once(tmp_path: Path) -> None:
    lines = sanitized_lines(RINGS, RINGS_CALLS, tmp_path)
    got, want = both(tmp_path, RINGS, RINGS_CALLS)
    assert "\n".join(lines) == got.strip() == want.strip()


HANDLED = """from collections.abc import Callable, Iterator


class Mine(Exception):
    def __init__(self, n: int) -> None:
        super().__init__(f"mine {n}")
        self.n: int = n


def handled(f: Callable[[], None]) -> None:
    try:
        raise Mine(3)
    except Mine as e:
        f()
        f()
        print("after", e.n)
    f()


def closing(f: Callable[[], None]) -> None:
    try:
        raise KeyError("k")
    finally:
        f()


def steps(f: Callable[[], None]) -> Iterator[int]:
    try:
        raise OSError("o")
    except OSError:
        f()
        yield 1
        f()
    f()
"""

HANDLED_CALLS = """import sys
import mod


def seen():
    e = sys.exc_info()[1]
    print(repr(e), getattr(e, "n", None), repr(e and e.__context__))


def again():
    raise


def show(call, *given):
    try:
        call(*given)
    except BaseException as e:
        print(repr(e), repr(e.__context__), e.__cause__)


mod.handled(seen)
show(mod.handled, again)
show(mod.closing, seen)
show(mod.closing, again)
g = mod.steps(seen)
next(g)
seen()
show(next, g)
try:
    raise ValueError("outer")
except ValueError:
    mod.handled(seen)
    seen()
"""


def test_python_code_that_a_module_calls_sees_the_exception_it_handles(tmp_path: Path) -> None:
    lines = sanitized_lines(HANDLED, HANDLED_CALLS, tmp_path)
    got, want = both(tmp_path, HANDLED, HANDLED_CALLS)
    assert "\n".join(lines) == got.strip() == want.strip()
