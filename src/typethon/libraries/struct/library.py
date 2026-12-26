from typethon.libraries.struct.forms import MODULE, lower_struct
from typethon.middle.library import Library, Phase, Stage

LIBRARY = Library(
    MODULE,
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_struct(tree, given.errors)),),
    packages=(MODULE,),
    writes=("_struct_*",),
)
