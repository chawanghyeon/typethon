import ast

from typethon.libraries.filesystem.library import FILES
from typethon.libraries.pathlib.forms import MODULE, lower_paths
from typethon.middle.library import Distinct, Library, Phase, Picked, Stage, Variant, defined_in, internal_name
from typethon.middle.natives import native_table
from typethon.middle.types import STR, OptT, PythonTwin

PARTS = ("name", "stem", "suffix", "suffixes", "parent", "parents", "parts", "anchor", "drive", "root")
OPENED = "`open` of a Path is written `with p.open(...) as f:` or `f = p.open(...)`, where a file is made"
PATH = Distinct(
    qualified="pathlib.Path",
    properties=frozenset(PARTS),
    operators={ast.Div: "divide"},
    refused={"open": OPENED},
    unequal="compare `str(path)` with the text, or `Path(text)` with the path",
    twin=PythonTwin(MODULE, "Path", text_class="PosixPath"),
)
CODED = {"Path__read_text": 1, "Path__write_text": 2}
LIBRARY = Library(
    name=MODULE,
    natives=native_table({"fs_raw": ((STR,), PATH.newtype)}, (FILES,)),
    distinct=(PATH,),
    sources=defined_in(MODULE),
    variants={
        internal_name(MODULE, name): (
            Variant(internal_name(MODULE, f"{name}_coded"), at, "encoding", Picked.TYPE, (STR, OptT(STR))),
        )
        for name, at in CODED.items()
    },
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_paths(tree)),),
    pure=("Path", "PurePath", "pathlib.Path"),
)
