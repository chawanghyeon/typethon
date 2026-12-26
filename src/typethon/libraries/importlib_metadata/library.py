from typethon.middle.library import Header, Library, Phase, Refusal, Stage, defined_in
from typethon.middle.limits import Waits
from typethon.middle.natives import Signatures, native_table
from typethon.middle.types import STR
from typethon.syntax.import_forms import whole_imports

MODULE, HEADER = "importlib.metadata", "system/package_version.h"
CALLS: Signatures = {"package_version": ((STR,), Waits(STR))}
CONSTANT = "a program carries no installed packages; write what you read of one as a constant"
REASONS = {
    **dict.fromkeys(("Distribution", "distribution", "distributions", "files", "metadata", "requires"), CONSTANT),
    "entry_points": "it finds plugins that are installed when the program runs; import the modules by name and keep "
    "their functions in a dict",
}


LIBRARY = Library(
    MODULE,
    native_table(CALLS, (HEADER,)),
    sources=defined_in(MODULE),
    refused={f"{MODULE}.{name}": Refusal(f"typethon has no `{MODULE}.{name}`", why) for name, why in REASONS.items()},
    headers=(Header(HEADER),),
    stages=(Stage(Phase.WRITTEN, lambda tree, given: whole_imports(tree, ("importlib",), (MODULE,))),),
    versioned=True,
)
