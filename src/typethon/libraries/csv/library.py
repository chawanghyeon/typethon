from typethon.libraries.csv.forms import CSV, lower_csv
from typethon.middle.library import Library, Phase, Stage, defined_in

LIBRARY = Library(
    CSV,
    sources=defined_in(CSV),
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_csv(tree, given.errors)),),
)
