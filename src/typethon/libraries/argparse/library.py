from typethon.libraries.argparse.lower import lower_argparse
from typethon.middle.library import Library, Phase, Stage

LIBRARY = Library(
    "argparse",
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_argparse(tree, given.errors, given.runs)),),
    packages=("argparse",),
    writes=("_argp_*",),
)
