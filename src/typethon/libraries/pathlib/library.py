import ast

from typethon.libraries.filesystem.library import FILES
from typethon.libraries.pathlib.forms import MODULE, PURE, WALK, lower_paths
from typethon.middle.library import Distinct, Library, Phase, Picked, Refusal, Stage, Variant, defined_in, internal_name
from typethon.middle.natives import Native
from typethon.middle.types import STR, NewT, OptT, PythonTwin
from typethon.middle.version import PYTHON

UNREAD = ("as_posix", "joinpath", "with_name", "with_stem", "with_suffix")
PARTS = ("name", "stem", "suffix", "suffixes", "parent", "parents", "parts", "anchor", "drive", "root")
OPENED = "`open` of a Path is written `with p.open(...) as f:` or `f = p.open(...)`, where a file is made"
WALKED = "`walk` of a Path is written `for root, dirs, files in path.walk():`, or as `os.walk(path)` elsewhere"
COPIED = "typethon's `Path` has no method `{}`; write `shutil.{}(path, target)`"
INSTEAD = {"copy": "copy2", "move": "move"}
WHOLE = "full_match"
SINCE = {
    WALK: (312, "for root, dirs, files in os.walk(path):"),
    "is_junction": (312, "False"),
    WHOLE: (313, "path.match(pattern)"),
}
NEW = {
    name: f"`{name}` of a path came with Python 3.{since % 100}, and this is Python 3.{PYTHON % 100}; write `{text}`"
    for name, (since, text) in SINCE.items()
    if since > PYTHON
}
UNEQUAL = "compare `str(path)` with the text, or `Path(text)` with the path"
OF_WINDOWS = Refusal("typethon compiles for Linux and macOS", "write `PurePath`, whose paths are those of the system")
PATH = Distinct(
    qualified=f"{MODULE}.Path",
    properties=frozenset(PARTS),
    operators={ast.Div: "divide"},
    refused={
        "open": OPENED,
        WALK: WALKED,
        **{name: COPIED.format(name, function) for name, function in INSTEAD.items()},
        **NEW,
    },
    unequal=UNEQUAL,
    twin=PythonTwin(MODULE, "Path", text_class="PosixPath"),
    above=(PURE,),
)
PURE_PATH = Distinct(
    qualified=f"{MODULE}.{PURE}",
    properties=PATH.properties,
    operators=PATH.operators,
    refused={name: said for name, said in NEW.items() if name == WHOLE},
    unequal=UNEQUAL.replace("`Path(", f"`{PURE}("),
    twin=PythonTwin(MODULE, PURE, text_class="PurePosixPath"),
)
CODED = {"Path__read_text": 1, "Path__write_text": 2}


def reading(kind: NewT) -> tuple[Native, ...]:
    return (Native((STR,), kind, "tt_fs_raw", (FILES,)),)


LIBRARY = Library(
    name=MODULE,
    natives={"fs_raw": reading(PATH.newtype), "pure_raw": reading(PURE_PATH.newtype)},
    distinct=(PATH, PURE_PATH),
    sources=defined_in(MODULE),
    refused={f"{MODULE}.{name}": OF_WINDOWS for name in ("PureWindowsPath", "WindowsPath")},
    variants={
        internal_name(MODULE, name): (
            Variant(internal_name(MODULE, f"{name}_coded"), at, "encoding", Picked.TYPE, (STR, OptT(STR))),
        )
        for name, at in CODED.items()
    },
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_paths(tree, given.errors)),),
    pure=(
        *("Path", "PurePath", f"{MODULE}.Path"),
        *(f"{MODULE}.{kind}.{name}" for kind in ("Path", PURE) for name in UNREAD),
    ),
    folder_class="Path",
    offers=("Path.cwd", "Path.home"),
)
