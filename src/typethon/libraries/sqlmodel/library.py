from typethon.libraries.sqlmodel.lower import lower_sqlmodel, unalias_sqlmodel
from typethon.middle.library import Library, LiteralCalls, Phase, Stage
from typethon.syntax.expressions import named

LIBRARY = Library(
    "sqlmodel",
    packages=("sqlmodel",),
    stages=(
        Stage(Phase.WRITTEN, lambda tree, given: unalias_sqlmodel(tree)),
        Stage(Phase.PROGRAMS, lambda tree, given: lower_sqlmodel(tree, given.errors)),
    ),
    writes=("ArgumentError", "InvalidRequestError", "MultipleResultsFound", "NoResultFound", "Session", "Sql*"),
    literal_calls=lambda tree: LiteralCalls(lambda func: named(func, ("Field",))),
)
