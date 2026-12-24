from typethon.libraries.anyio.forms import MODULE, lower_anyio
from typethon.middle.library import Library, Phase, Stage

LIBRARY = Library(
    MODULE,
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_anyio(tree, given.errors)),),
    packages=(MODULE,),
)
