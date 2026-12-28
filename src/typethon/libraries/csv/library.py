from typethon.libraries.csv.forms import CSV, lower_csv
from typethon.middle.library import Library, Phase, Stage, defined_in

LIBRARY = Library(
    CSV,
    sources=defined_in(CSV),
    overloads={"field_size_limit": (("field_size_limit__to", lambda c: bool(c.args or c.keywords)),)},
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_csv(tree, given.errors)),),
)
