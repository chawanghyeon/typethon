from typethon.libraries.entries import entries
from typethon.libraries.os.forms import MEMBERS, MODULE, PATH_FUNCTIONS, lower_os
from typethon.libraries.os.rewrite import lower
from typethon.libraries.os.table import CONSTANTS, TABLE, with_files
from typethon.middle.library import Library, Phase, Stage, visiting

LIBRARY = Library(
    name=MODULE,
    module=True,
    derived=entries({key: with_files(entry) for key, entry in TABLE.items()}),
    constants=CONSTANTS,
    lower=lambda given: visiting(lower(given)),
    rewritten={MODULE: (*MEMBERS, "environ", "path"), f"{MODULE}.path": PATH_FUNCTIONS},
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_os(tree, given.errors)),),
)
