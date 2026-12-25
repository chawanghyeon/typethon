from typethon.libraries.entries import entries
from typethon.libraries.os.forms import MEMBERS, MODULE, PATH_FUNCTIONS, lower_os
from typethon.libraries.os.rewrite import lower
from typethon.libraries.os.table import CONSTANTS, TABLE
from typethon.middle.library import Library, Phase, Stage, visiting

LIBRARY = Library(
    name=MODULE,
    module=True,
    whole_names=(f"{MODULE}.terminal_size",),
    derived=entries(TABLE),
    constants=CONSTANTS,
    lower=lambda given: visiting(lower(given)),
    rewritten={MODULE: (*MEMBERS, "environ", "path"), f"{MODULE}.path": PATH_FUNCTIONS},
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_os(tree, given.errors, given.executable)),),
    pure=tuple(f"{MODULE}.path.{name}" for name in ("basename", "dirname", "join", "normpath", "split", "splitext")),
    outside=(f"{MODULE}.environ",),
)
