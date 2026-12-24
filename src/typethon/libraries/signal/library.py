from typethon.libraries.signal.forms import MODULE, NATIVES, SIGNALS, lower_signals
from typethon.middle.library import Header, Library, Phase, Stage

LIBRARY = Library(
    MODULE,
    NATIVES,
    headers=(Header(SIGNALS),),
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_signals(tree, given.errors)),),
    packages=(MODULE,),
)
