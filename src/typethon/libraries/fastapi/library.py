import ast
from collections.abc import Iterator
from itertools import pairwise

from typethon.diagnostics.errors import Diagnostics, Fix, help_only
from typethon.libraries.auth.hashing import DIGEST
from typethon.libraries.fastapi.answers import EMITTERS, check_answers, note_fields
from typethon.libraries.fastapi.callables import name_made_callables
from typethon.libraries.fastapi.calls import check_of, encode, plain
from typethon.libraries.fastapi.collect import collect_web
from typethon.libraries.fastapi.dataclasses import routed_dataclasses
from typethon.libraries.fastapi.factory import made_apps, misses_app, unfold_makers
from typethon.libraries.fastapi.files import mime_function
from typethon.libraries.fastapi.handlers import HANDLER
from typethon.libraries.fastapi.main import ENTRY, INNER, LIFESPAN, REQUEST, entries, web_main
from typethon.libraries.fastapi.names import SOLVED, V
from typethon.libraries.fastapi.natives import EVENTS, NATIVES, SEND, WEB, WEB_FORMS, WEB_STREAM, WEBSOCKET
from typethon.libraries.fastapi.options import app_by_name
from typethon.libraries.fastapi.origin import lower_origins
from typethon.libraries.fastapi.params import MARKERS, unit_of
from typethon.libraries.fastapi.security import CLASSES
from typethon.libraries.fastapi.serving import commands, runs_in
from typethon.libraries.fastapi.testclient import drop_tests
from typethon.libraries.fastapi.web_model import WebServer
from typethon.libraries.filesystem.library import SOCKETS
from typethon.libraries.json.crossing import crossing
from typethon.libraries.json.forms import ANY
from typethon.libraries.json.support import TREE
from typethon.libraries.pydantic.attributes import inherited_properties, read_properties
from typethon.libraries.pydantic.finish import check_schema_names
from typethon.libraries.pydantic.limits import KINDS, is_bound
from typethon.libraries.pydantic.rewrite import GIVEN_FIELDS
from typethon.middle.library import (
    Derived,
    Emitted,
    Expansion,
    Header,
    Library,
    LiteralCalls,
    Phase,
    Stage,
    Support,
    Variant,
)
from typethon.middle.natives import PREFIX
from typethon.middle.program import Program
from typethon.middle.types import COPY_RAISES, ClassRules
from typethon.syntax.imports import imports_in
from typethon.syntax.made_names import made_name

NAME, SERVED_BY = "fastapi", "uvicorn"
STARTED = (ENTRY, INNER, LIFESPAN, REQUEST)
NO_APP = "`uvicorn` serves only an app of this program, and no file of it that runs has `app = FastAPI(...)`"
APP_IMPORT = help_only(
    "import the app where the program starts, as `from package.app import app`, and write `uvicorn.run(app)` in the "
    'guard; a text such as `"package.app:app"` does not bring that file into the program'
)
HTTP = ("server/url.h", "server/http_request.h", "server/proxy.h", "server/http.h", "server/stream.h")
SERVER = (*HTTP, "server/form.h", WEB, WEB_FORMS, WEBSOCKET, WEB_STREAM, EVENTS, "server/web_main.h")
NEEDS = {"server/http.h": SOCKETS, "server/form.h": TREE, WEBSOCKET: DIGEST, SEND: DIGEST}


def support(emitted: Emitted) -> Support:
    server = emitted.kept
    if not isinstance(server, WebServer):
        return Support()
    files = [Header(SEND), mime_function()] if server.files else []
    return Support([*map(Header, SERVER), *files])


def listed(files: tuple[str, ...]) -> Iterator[Header]:
    for before, file in pairwise(("", *files)):
        needs = tuple(need for need in (before, NEEDS.get(file, "")) if need)
        yield Header(file, needs=needs, late=True, on_loop=True)


def is_app(tree: ast.Module) -> bool:
    return bool(made_apps(tree, unit_of(tree)))


def app_import(tree: ast.Module, errors: Diagnostics) -> Fix:
    runs = [*runs_in(tree, unit_of(tree))]
    return (app_by_name(runs[0], errors.top_at(runs[0])) if len(runs) == 1 else None) or APP_IMPORT


def without_tests(tree: ast.Module, expansion: Expansion) -> None:
    errors = expansion.errors
    if is_app(tree) or misses_app(errors):
        drop_tests(tree)
    elif not errors.found:
        for found in [i for i in imports_in(tree) if i.module == SERVED_BY][:1]:
            errors.unresolved(found.statement, NO_APP, app_import(tree, errors))
            errors.settle(tree)


def parameter_markers(tree: ast.Module) -> LiteralCalls:
    imports = unit_of(tree).imports
    displays = frozenset(("openapi_examples",))
    return LiteralCalls(lambda func: imports.web_name(func) in MARKERS, displays, KINDS, is_bound)


def collect(tree: ast.Module, expansion: Expansion) -> None:
    server = collect_web(tree, expansion.errors, expansion.libraries, expansion.renames)
    if server is None:
        return
    expansion.kept[NAME] = server
    expansion.needs.add(ANY)
    expansion.called |= entries(server) | inherited_properties(tree)
    if any(s.flags.exclude_unset for s in server.specs):
        expansion.needs.add(GIVEN_FIELDS)


def finish(prog: Program, expansion: Expansion) -> None:
    server = expansion.kept.get(NAME)
    if isinstance(server, WebServer):
        prog.hooks += read_properties(prog)
        crossing(prog).drops_defaults |= any(s.flags.exclude_defaults for s in server.specs)
        note_fields(prog, server)
        check_schema_names(prog, expansion.errors)
        check_answers(prog, server, expansion.errors)


LIBRARY = Library(
    NAME,
    natives=NATIVES,
    derived={
        f"web_{kind}": Derived(emit, check_of(kind), runs=True, reaches=STARTED if kind == "serve" else ())
        for kind, emit in EMITTERS.items()
    },
    functions={f"{PREFIX}web_encode": encode, f"{PREFIX}web_plain": plain},
    variants={"WebHeaders.get": (Variant("WebHeaders.$get_or", 1, "default"),)},
    calls_into=((HANDLER, made_name(f"{V}{SOLVED}")), "FastAPI"),
    writes=(
        "Web*",
        "WEB_*",
        "BaseHTTPMiddleware",
        "FileRanges",
        "HTTPException",
        "RequestValidationError",
        "UploadFile",
        *CLASSES,
    ),
    support=support,
    headers=tuple(listed((*SERVER, SEND))),
    entry=web_main,
    class_rules={"WebSocket": ClassRules(handle=True, uncopied=COPY_RAISES)},
    runs_first=(LIFESPAN,),
    rewritten={NAME: ()},
    packages=("starlette", "uvicorn"),
    stages=(
        Stage(Phase.WRITTEN, without_tests),
        Stage(Phase.WRITTEN, lambda tree, given: name_made_callables(tree, given.errors)),
        Stage(Phase.NAMED, lambda tree, given: routed_dataclasses(tree, given.errors)),
        Stage(Phase.INCLUDED, lambda tree, given: lower_origins(tree, given.errors)),
        Stage(Phase.PROGRAMS, collect),
    ),
    finish=finish,
    unfolds=unfold_makers,
    serves=is_app,
    commands=commands,
    literal_calls=parameter_markers,
)
