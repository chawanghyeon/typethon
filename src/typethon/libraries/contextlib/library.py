from typethon.libraries.contextlib.forms import lower_contextlib
from typethon.middle.library import Library, Phase, Stage

LIBRARY = Library(
    "contextlib", stages=(Stage(Phase.DECORATED, lambda tree, given: lower_contextlib(tree, given.errors)),)
)
