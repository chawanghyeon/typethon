import ast

from typethon.libraries.sqlite3 import calls, rows
from typethon.libraries.sqlite3.forms import MODULE, collect_sqlite
from typethon.libraries.sqlite3.prelude import CURSOR, NATIVES, H
from typethon.middle.library import Derived, Expansion, Library, Phase, Stage
from typethon.middle.types import ClassRules


def collect(tree: ast.Module, expansion: Expansion) -> None:
    if collect_sqlite(tree, expansion.errors, expansion.executable):
        expansion.kept[MODULE] = True


SQLITE3 = Library(
    name=MODULE,
    packages=(MODULE,),
    natives=NATIVES,
    derived={
        calls.PACK: Derived(rows.pack, calls.packing(calls.PACK)),
        calls.PACKS: Derived(rows.packs, calls.packing(calls.PACKS)),
        calls.ONE: Derived(rows.one),
        calls.ALL: Derived(rows.many),
        calls.MANY: Derived(rows.many),
    },
    methods=calls.ROWS,
    prepare={method: calls.prepared(name) for method, name in calls.PREPARED.items()},
    runtime=rows.runtime,
    class_rules={CURSOR: ClassRules(lends=True)},
    hidden={"$sqlite_handle": H},
    stages=(Stage(Phase.PROGRAMS, collect),),
)
