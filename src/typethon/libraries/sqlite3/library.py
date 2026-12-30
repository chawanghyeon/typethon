import ast

from typethon.libraries.json.forms import ANY
from typethon.libraries.json.support import TREE
from typethon.libraries.sqlite3 import calls, rows
from typethon.libraries.sqlite3.forms import MODULE, collect_sqlite
from typethon.libraries.sqlite3.prelude import (
    CONNECTION,
    CURSOR,
    NAMES,
    NATIVES,
    ROW,
    ROW_CURSOR,
    SQLITE,
    SQLITE_ANY,
    H,
)
from typethon.middle.library import Derived, Expansion, Header, Library, Phase, Stage
from typethon.middle.types import COPY_RAISES, ClassRules


def add_connections(tree: ast.Module, given: Expansion) -> None:
    if collect_sqlite(tree, given.errors, given.executable):
        given.needs.add(ANY)
    given.called.update(rows.NATIVE_ERRORS)


SQLITE3 = Library(
    name=MODULE,
    packages=(MODULE,),
    writes=NAMES,
    natives=NATIVES,
    derived={
        calls.PACK: Derived(rows.pack, calls.packing(calls.PACK)),
        calls.PACKS: Derived(rows.packs, calls.packing(calls.PACKS)),
        calls.ONE: Derived(rows.one),
        calls.ALL: Derived(rows.many),
        calls.MANY: Derived(rows.many),
    },
    methods=calls.ROWS,
    unplaced=calls.UNPLACED,
    prepare={method: calls.prepared(name) for method, name in calls.PREPARED.items()},
    type_headers={H: (SQLITE,)},
    headers=(
        Header(SQLITE, link=("-lsqlite3",), before=rows.error_numbers),
        Header(SQLITE_ANY, needs=(SQLITE, TREE), late=True),
    ),
    class_rules={
        **dict.fromkeys((CURSOR, ROW_CURSOR), ClassRules(lends=True, uncopied=COPY_RAISES)),
        ROW: ClassRules(uncopied=COPY_RAISES),
        CONNECTION: ClassRules(uncopied=COPY_RAISES),
    },
    hidden={"$sqlite_handle": H},
    steady=("lastrowid",),
    stages=(Stage(Phase.PROGRAMS, add_connections),),
)
