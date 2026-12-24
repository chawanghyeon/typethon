from typethon.libraries.contextlib.forms import lower_context_forms
from typethon.middle.library import Library, Phase, Stage

LIBRARY = Library(
    "contextlib", stages=(Stage(Phase.DECORATED, lambda tree, given: lower_context_forms(tree, given.errors)),)
)
