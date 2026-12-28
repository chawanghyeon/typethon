from typethon.libraries.filesystem.library import PRINTED
from typethon.libraries.io.forms import MODULE, UNSUPPORTED, name_files, own_files
from typethon.middle.library import Errors, Library, Phase, Stage, defined_in, internal_name
from typethon.middle.types import BFILE, FILE

LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    hidden={"$text_file": FILE, "$byte_file": BFILE, "$printed": PRINTED},
    walked_by={
        internal_name(MODULE, "TextIO"): internal_name(MODULE, "text_lines"),
        internal_name(MODULE, "BinaryIO"): internal_name(MODULE, "byte_lines"),
    },
    imported_from={"TextIO": "typing", "BinaryIO": "typing"},
    errors=Errors({UNSUPPORTED: ("OSError", "ValueError")}, after="OSError", homes={UNSUPPORTED: MODULE}),
    stages=(
        Stage(Phase.NAMED, lambda tree, given: name_files(tree, given.errors)),
        Stage(Phase.DECORATED, lambda tree, given: own_files(tree)),
    ),
)
