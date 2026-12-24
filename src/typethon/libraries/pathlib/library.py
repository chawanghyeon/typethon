import ast

from typethon.libraries.filesystem.library import FILES
from typethon.libraries.pathlib.forms import MODULE, lower_paths
from typethon.middle.library import Distinct, Library, Phase, Stage, defined_in
from typethon.middle.natives import native_table
from typethon.middle.types import STR

PARTS = ("name", "stem", "suffix", "suffixes", "parent", "parents", "parts", "anchor", "drive", "root")
OPENED = "`open` of a Path is written `with p.open(...) as f:` or `f = p.open(...)`, where a file is made"
SHOWN = "CPython shows a `Path` as `PosixPath('...')`, which typethon does not print"
PATH = Distinct(
    qualified="pathlib.Path",
    properties=frozenset(PARTS),
    operators={ast.Div: "divide"},
    refused={"open": OPENED},
    unequal="compare `str(path)` with the text, or `Path(text)` with the path",
    unshown=(SHOWN, "show `str(path)`"),
)
LIBRARY = Library(
    name=MODULE,
    natives=native_table({"fs_raw": ((STR,), PATH.newtype)}, (FILES,)),
    distinct=(PATH,),
    sources=defined_in(MODULE),
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_paths(tree)),),
)
