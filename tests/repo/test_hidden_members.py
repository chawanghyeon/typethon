import ast
import importlib
import inspect
import re
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from types import FunctionType
from typing import TypeGuard

import pytest

from typethon import driver
from typethon.diagnostics.errors import Diagnostics
from typethon.expand.library_source import Source, read
from typethon.libraries.registry import LIBRARIES
from typethon.syntax.made_names import MARK, made_name
from typethon.syntax.names import is_store
from typethon.validate.class_shape import initializer

ROOT = Path(__file__).parents[2]
STANDS = re.compile(r"\bttw\d*__")
FIELD = re.compile(r"\bself\.(\w+)")
GIVEN_LATER = {
    "codecs.IncrementalDecoder.buffer",
    "fractions.Fraction.is_integer",
    "logging.LogRecord.message",
    "mimetypes.MimeTypes.guess_file_type",
    "xml.etree.ElementTree.ParseError.code",
    "urllib.error.HTTPError.closed",
    "urllib.error.HTTPError.read",
    "urllib.error.HTTPError.readline",
    "xml.etree.ElementTree.ParseError.position",
}
OF_ANOTHER_CLASS = {
    "email.message.Message": "EmailMessage",
    "http.HTTPStatus": "HTTPStatus members",
    "http.server.HTTPStatus": "HTTPStatus members",
    "codecs.StreamReaderWriter": "the stream it holds",
    "configparser.SectionProxy": "the converters of a parser",
    "logging.Handler": "FileHandler",
}
PACKAGES = ("pydantic", "fastapi", "starlette.requests", "starlette.responses", "sqlite3", "jwt", "pwdlib", "sqlmodel")
STANDS_FOR = {
    "HttpSessionHeaders": "requests.structures.CaseInsensitiveDict",
    "HttpxSessionHeaders": "httpx.Headers",
    "WebHeaders": "starlette.datastructures.MutableHeaders",
    "WebSession": "starlette.middleware.sessions.Session",
}
WRITERS = (
    "tests/run/functions/async_stream_methods.py",
    "tests/run/models/secret.py",
    "tests/run/models/url_types.py",
    "tests/run/models/validation_error_objects.py",
    "tests/run/modules/library_decimal_context.py",
    "tests/run/modules/library_re_bytes.py",
    "tests/run/modules/library_time.py",
    "tests/run/modules/random_objects.py",
    "tests/run/modules/re_run_time_patterns.py",
    "tests/run/modules/requests_malformed.py",
    "tests/run/modules/sqlite_basics.py",
    "tests/run/modules/sqlmodel_heroes.py",
    "tests/run/modules/urllib_openers.py",
    "tests/run/programs/async_children.py",
    "tests/web/docs_security_password_helpers.py",
    "tests/web/middleware_settings.py",
)


def fields_of(part: type | FunctionType | None) -> set[str]:
    try:
        return set() if part is None else set(FIELD.findall(inspect.getsource(part)))
    except (OSError, TypeError):
        return set()


@cache
def real_members(cls: type) -> frozenset[str]:
    names = set(dir(cls))
    for part in inspect.getmro(cls)[:-1]:
        names |= set(vars(part).get("__annotations__", {}))
        for source in (part, vars(part).get("__init__")):
            names |= fields_of(source)
    return frozenset(names)


def constructed_with(cls: type) -> frozenset[str] | None:
    try:
        found = inspect.signature(cls).parameters
    except (TypeError, ValueError):
        return None
    loose = any(p.kind in (p.VAR_KEYWORD, p.VAR_POSITIONAL) for p in found.values())
    return None if loose else frozenset(found)


def stored(function: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[str]:
    for node in ast.walk(function):
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store) and ast.unparse(node.value) == "self":
            yield node.attr


def members(cls: ast.ClassDef) -> Iterator[str]:
    for item in cls.body:
        if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
            yield item.name
            yield from stored(item)
        elif isinstance(item, ast.AnnAssign):
            yield ast.unparse(item.target)


def parameters(cls: ast.ClassDef) -> list[str]:
    made = initializer(cls)
    return [] if made is None else [a.arg for a in [*made.args.args[1:], *made.args.kwonlyargs]]


def hidden(name: str) -> bool:
    return made_name(name).startswith(MARK) or (name.startswith("__") and name.endswith("__"))


def spelled(cls: ast.ClassDef, real: type, label: str) -> Iterator[str]:
    has = real_members(real)
    if label not in OF_ANOTHER_CLASS:
        found = [f"{label}.{name}" for name in dict.fromkeys(members(cls)) if name not in has and not hidden(name)]
        yield from (member for member in found if member not in GIVEN_LATER)
    takes = constructed_with(real)
    if takes is not None and not issubclass(real, BaseException):
        yield from (f"{label}({name}=)" for name in parameters(cls) if name not in takes and not hidden(name))


def library_sources() -> dict[str, Source]:
    return {module: read(library, module) for library in LIBRARIES.known for module in library.sources}


def test_a_library_class_has_only_the_members_of_the_class_it_stands_for() -> None:
    found = []
    for module, source in library_sources().items():
        real = importlib.import_module("builtins" if module == "bytearray" else module)
        for name in source.exports:
            node, cls = source.defs.get(name), getattr(real, name, None)
            if isinstance(node, ast.ClassDef) and isinstance(cls, type):
                found += spelled(node, cls, f"{module}.{name}")
    assert " ".join(found) == ""


def real_class(shown: str) -> type | None:
    module, _, name = shown.rpartition(".")
    for package in (module,) if module else PACKAGES:
        try:
            found = getattr(importlib.import_module(package), name, None)
        except ImportError:
            continue
        if isinstance(found, type):
            return found
    return None


def defines(node: ast.stmt) -> TypeGuard[ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef]:
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return isinstance(node, ast.ClassDef)
    return [a.arg for a in node.args.args[:1]] not in (["self"], ["cls"]) and not node.decorator_list


class Written:
    def __init__(self, patch: pytest.MonkeyPatch) -> None:
        library_sources()
        self.definitions: dict[str, ast.stmt] = {}
        self.shown: dict[str, str] = {}
        self.met: list[Diagnostics] = []
        self.own: set[str] = set()
        self.parse, start = ast.parse, Diagnostics.__init__

        def started(errors: Diagnostics, *args: object, **options: object) -> None:
            start(errors, *args, **options)
            self.met.append(errors)

        patch.setattr(ast, "parse", self.kept)
        patch.setattr(Diagnostics, "__init__", started)

    def kept(self, source: str, filename: str = "<unknown>", mode: str = "exec") -> ast.AST:
        tree = self.parse(source, filename, mode)
        if isinstance(source, str) and STANDS.search(source) and isinstance(tree, ast.Module):
            self.definitions |= {STANDS.sub(MARK, n.name): n for n in tree.body if defines(n)}
        return tree

    def compile(self, path: str) -> None:
        source = (ROOT / path).read_text()
        driver.check(source)
        self.own |= {n.id for n in ast.walk(self.parse(source)) if isinstance(n, ast.Name) and is_store(n)}
        self.shown |= {name: shown for errors in self.met for name, shown in errors.shown.items()}


@pytest.fixture(scope="module")
def written() -> Iterator[Written]:
    with pytest.MonkeyPatch.context() as patch:
        found = Written(patch)
        for path in WRITERS:
            found.compile(path)
    yield found


def test_a_class_that_the_compiler_writes_has_only_the_members_of_the_class_it_stands_for(written: Written) -> None:
    found, compared = [], 0
    for name, node in written.definitions.items():
        real = real_class(STANDS_FOR.get(name) or written.shown.get(name, name))
        if isinstance(node, ast.ClassDef) and real is not None:
            compared += 1
            found += spelled(node, real, written.shown.get(name, name))
    assert " ".join(found) == ""
    assert compared > 40


def test_a_program_cannot_spell_the_name_of_a_definition_that_the_compiler_writes(written: Written) -> None:
    exported = {name for source in library_sources().values() for name in source.defs}
    found = [n for n in written.definitions if not (hidden(n) or LIBRARIES.writes(n) or n in exported | written.own)]
    assert " ".join(found) == ""
